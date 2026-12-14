// SPDX-License-Identifier: GPL-3.0-or-later
#include "pipeline_cache.h"
#include "pipeline_cache_file.h"
#include "cache_publish.h"
#include <cerrno>
#include "pipeline_cache_id.h"
#include "present_recovery.h"
#include "renderer_options.h"
#include "core/logging.h"
#include <rex/cvar.h>
#include <rex/runtime.h>
#include <rex/filesystem.h>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <mutex>
#include <thread>
#include <condition_variable>
#if defined(__SWITCH__)
#include <switch.h>
#include <unistd.h>
#endif
REXCVAR_DEFINE_BOOL(eot_switch_pipeline_cache,true,"EdgeOfTime/Switch","Keep compiled Vulkan pipelines between launches")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_switch_prewarm,true,"EdgeOfTime/Switch","Build previously observed pipelines before starting the guest")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_switch_present_recovery,true,"EdgeOfTime/Switch","Recover empty presents from the same frame's completed resolve")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
namespace eot::nx {
bool PipelineCacheEnabled(){return REXCVAR_GET(eot_switch_pipeline_cache);}
bool PipelinePrewarmEnabled(){return REXCVAR_GET(eot_switch_prewarm);}
bool PresentRecoveryEnabled(){return REXCVAR_GET(eot_switch_present_recovery);}
std::string ObservedPipelineName(){return std::string("pso_drawn_switch_")+kObservedPipelineId.substr(0,16)+".csv";}
namespace {
std::uint64_t NowMs(){return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();}
struct CsvJob {std::string path,header;std::vector<std::string> rows;};
struct Manager {
 std::mutex mutex;std::condition_variable cv;std::thread worker;bool stop=false,initialized=false;
 VkDevice device=VK_NULL_HANDLE;VkPipelineCache cache=VK_NULL_HANDLE;
 PipelineCacheHeader id{};std::filesystem::path path;
 std::atomic<std::uint64_t> dirty{0},last_build{0};std::uint64_t saved=0,last_save=0,retry_after=0;unsigned save_failures=0;
 std::vector<CsvJob> jobs;std::size_t queued_bytes=0;
 ~Manager(){if(worker.joinable()){ {std::lock_guard lock(mutex);stop=true;}cv.notify_all();worker.join();}}
};
// Process-lifetime owner avoids destruction before VideoState's Vulkan device.
// OnShutdown and the device release path explicitly stop/join the owned worker.
Manager& manager(){static Manager* m=new Manager;return *m;}
std::vector<std::uint8_t> LoadFile(Manager& m,const std::string& path) {
 FILE* f=std::fopen(path.c_str(),"rb");if(!f)return {};
 PipelineCacheHeader h{};std::vector<std::uint8_t> data;
 bool okay=std::fseek(f,0,SEEK_END)==0;const long length=okay?std::ftell(f):-1;
 okay=okay && length>=80 && length<=static_cast<long>(80+kPipelineCacheMax) && std::fseek(f,0,SEEK_SET)==0 &&
  std::fread(&h,1,sizeof(h),f)==sizeof(h) && ValidCacheHeader(h,m.id,length);
 if(okay){data.resize(h.bytes);okay=std::fread(data.data(),1,data.size(),f)==data.size() && ValidCachePayload(h,data);}
 std::fclose(f);if(!okay){EOT_WARN("[nx_pipeline_cache] ignored invalid or incompatible cache");data.clear();}
 return data;
}
std::vector<std::uint8_t> Load(Manager& m) {
 auto bytes=LoadFile(m,m.path.string());
 if(bytes.empty()) {
  bytes=LoadFile(m,m.path.string()+".bak");
  if(!bytes.empty())EOT_INFO("[nx_pipeline_cache] recovered valid backup");
 }
 return bytes;
}
struct CacheFileOps {
 bool exists(const std::string& path,int& error){std::error_code ec;const bool yes=std::filesystem::exists(path,ec);error=ec.value();return yes;}
 int remove(const std::string& path){return std::remove(path.c_str())==0?0:errno;}
 int rename(const std::string& from,const std::string& to){return std::rename(from.c_str(),to.c_str())==0?0:errno;}
};
bool Flush(FILE* f) {
 if(std::fflush(f)!=0)return false;
#if defined(__SWITCH__)
 return fsync(fileno(f))==0;
#else
 return true;
#endif
}
void Save(Manager& m) {
 if(!m.cache)return;
 const auto generation=m.dirty.load();if(generation==m.saved)return;
 std::size_t size=0;auto result=vkGetPipelineCacheData(m.device,m.cache,&size,nullptr);
 if(result!=VK_SUCCESS || size<32 || size>kPipelineCacheMax){m.last_save=NowMs();return;}
 std::vector<std::uint8_t> data(size);result=vkGetPipelineCacheData(m.device,m.cache,&size,data.data());
 // A concurrent first-use compile may grow the cache. Never publish an incomplete snapshot.
 if(result!=VK_SUCCESS || size<32 || size>data.size()){m.last_save=NowMs();return;}data.resize(size);
 auto h=m.id;h.bytes=static_cast<std::uint32_t>(size);h.checksum=CacheChecksum(data);
 if(!ValidCachePayload(h,data)){m.last_save=NowMs();return;}
 std::error_code ec;std::filesystem::create_directories(m.path.parent_path(),ec);
 const auto temporary=m.path.string()+".tmp";FILE* f=std::fopen(temporary.c_str(),"wb");bool okay=false;
 if(f){okay=std::fwrite(&h,1,sizeof(h),f)==sizeof(h) && std::fwrite(data.data(),1,data.size(),f)==data.size() && Flush(f);okay=std::fclose(f)==0 && okay;}
 CachePublishResult published{false,"write/flush/close",errno};
 if(okay){CacheFileOps ops;published=PublishCache(temporary,m.path.string(),ops);okay=published.okay;}
 m.last_save=NowMs();
 if(okay){m.saved=generation;m.save_failures=0;m.retry_after=0;EOT_INFO("[nx_pipeline_cache] saved {} KB ({} pipelines), worker thread",size/1024,generation);}
 else {
  ++m.save_failures;const auto seconds=std::min(300u,30u*std::min(m.save_failures,10u));m.retry_after=m.last_save+seconds*1000u;
  EOT_WARN("[nx_pipeline_cache] save failed stage={} errno={} restore_errno={}; retry in {} s; valid cache/backup retained",
    published.stage,published.error,published.restore_error,seconds);
 }
}
void WriteCsv(const CsvJob& j) {
 std::error_code ec;std::filesystem::create_directories(std::filesystem::path(j.path).parent_path(),ec);
 FILE* f=std::fopen(j.path.c_str(),"ab+");if(!f){EOT_WARN("[nx_prewarm] record write failed");return;}
 bool okay=std::fseek(f,0,SEEK_END)==0;long size=okay?std::ftell(f):-1;
 if(size==0)okay=std::fwrite(j.header.data(),1,j.header.size(),f)==j.header.size() && std::fputc('\n',f)!=EOF;
 // Bound the journal; corrupt/truncated records are rejected by the CSV parser at boot.
 if(size<0 || size>8*1024*1024)okay=false;
 for(const auto& row:j.rows){if(!okay)break;okay=std::fwrite(row.data(),1,row.size(),f)==row.size() && std::fputc('\n',f)!=EOF;}
 if(okay)okay=Flush(f);okay=std::fclose(f)==0 && okay;
 if(!okay)EOT_WARN("[nx_prewarm] record write failed or journal limit reached");
}
void Writer(Manager& m) {
#if defined(__SWITCH__)
 svcSetThreadPriority(CUR_THREAD_HANDLE,0x3c);
#endif
 for(;;){std::vector<CsvJob> jobs;bool stop;
  {std::unique_lock lock(m.mutex);m.cv.wait_for(lock,std::chrono::milliseconds(100),[&]{return m.stop || !m.jobs.empty();});stop=m.stop;jobs.swap(m.jobs);m.queued_bytes=0;}
  for(const auto& job:jobs)WriteCsv(job);
  if(stop){Save(m);return;}
  if(NowMs()>=m.retry_after && CacheSaveDue(m.dirty.load(),m.saved,NowMs(),m.last_build.load(),m.last_save))Save(m);
 }
}
}
VkPipelineCache PipelineCacheFor(VkDevice device,const VkPhysicalDeviceProperties& props) {
 auto& m=manager();std::lock_guard lock(m.mutex);
 if(m.initialized)return m.device==device?m.cache:VK_NULL_HANDLE;
 m.initialized=true;m.device=device;m.last_save=NowMs();
 if(PipelineCacheEnabled()) {
  std::memcpy(m.id.magic,"EOTPC01",8);m.id.version=1;m.id.vendor=props.vendorID;m.id.device=props.deviceID;m.id.driver=props.driverVersion;
  std::memcpy(m.id.uuid.data(),props.pipelineCacheUUID,16);
  for(std::size_t i=0;i<32;++i)m.id.key[i]=static_cast<std::uint8_t>(std::stoul(kPipelineCacheId.substr(i*2,2),nullptr,16));
  auto* rt=rex::Runtime::instance();auto root=rt?rt->cache_root():rex::filesystem::GetExecutableFolder()/"cache-native";
  // Different shader experiments must not continually replace one another's
  // last good cache and backup. Leave the legacy single-file cache untouched.
  m.path=root/(std::string("pipelines-v1-")+kPipelineCacheId.substr(0,16)+
      (PixelSpecializationEnabled()?"-spec.bin":"-raw.bin"));auto bytes=Load(m);
  if(bytes.empty())bytes=LoadFile(m,(root/"pipelines-v1.bin").string());
  VkPipelineCacheCreateInfo info{VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO};info.initialDataSize=bytes.size();info.pInitialData=bytes.empty()?nullptr:bytes.data();
  auto result=vkCreatePipelineCache(device,&info,nullptr,&m.cache);
  if(result!=VK_SUCCESS && !bytes.empty()){info.initialDataSize=0;info.pInitialData=nullptr;m.cache=VK_NULL_HANDLE;result=vkCreatePipelineCache(device,&info,nullptr,&m.cache);bytes.clear();}
  if(result!=VK_SUCCESS)m.cache=VK_NULL_HANDLE;
  EOT_INFO("[nx_pipeline_cache] {} loaded={} KB key={}",m.cache?"active":"unavailable",bytes.size()/1024,kPipelineCacheId.substr(0,16));
 }
 m.worker=std::thread([&m]{Writer(m);});return m.cache;
}
void PipelineCacheBuilt(VkDevice device,bool success) {
 auto& m=manager();if(success && m.device==device && m.cache){m.last_build.store(NowMs());m.dirty.fetch_add(1);}
}
void QueuePipelineRecords(const std::string& path,const std::string& header,std::vector<std::string>& rows) {
 auto& m=manager();std::lock_guard lock(m.mutex);if(rows.empty())return;
 std::size_t bytes=0;for(const auto& row:rows)bytes+=row.size()+1;
 if(!m.worker.joinable() || m.stop || bytes>8*1024*1024 || m.queued_bytes+bytes>16*1024*1024){EOT_WARN("[nx_prewarm] record queue unavailable/full");rows.clear();return;}
 CsvJob job{path,header,{}};job.rows.swap(rows);m.queued_bytes+=bytes;m.jobs.push_back(std::move(job));m.cv.notify_one();
}
void ShutdownPipelineCache(VkDevice device) {
 auto& m=manager();if(m.device!=device)return;
 {std::lock_guard lock(m.mutex);m.stop=true;}m.cv.notify_all();if(m.worker.joinable())m.worker.join();
 if(m.cache){vkDestroyPipelineCache(device,m.cache,nullptr);m.cache=VK_NULL_HANDLE;}
 {std::lock_guard lock(m.mutex);m.device=VK_NULL_HANDLE;m.initialized=false;m.stop=false;m.dirty.store(0);m.last_build.store(0);m.saved=0;m.last_save=0;m.retry_after=0;m.save_failures=0;}
}
}
