// SPDX-License-Identifier: GPL-3.0-or-later
#include <array>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <mutex>
#include <span>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>
#include "pipeline_cache.h"
#include "pipeline_cache_file.h"
#include "cache_publish.h"
#include "pipeline_cache_id.h"
#include "present_recovery.h"
using u32=std::uint32_t;using u64=std::uint64_t;
static unsigned assertions=0;static void check(bool okay){++assertions;if(!okay){std::cerr<<"FAILED assertion "<<assertions<<'\n';std::exit(2);}}
static std::filesystem::path test_root;
namespace rex {struct Runtime {static Runtime* instance(){return nullptr;}std::filesystem::path cache_root(){return test_root;}};namespace filesystem {std::filesystem::path GetExecutableFolder(){return test_root;}}}
static bool eot_switch_pipeline_cache=true,eot_switch_prewarm=true,eot_switch_present_recovery=true;
#define REXCVAR_GET(name) name
#define EOT_INFO(...) ((void)0)
#define EOT_WARN(...) ((void)0)
static std::thread::id main_thread;static std::atomic<bool> query_on_main{false};
static std::vector<std::uint8_t> driver_bytes;static std::vector<std::size_t> initial_sizes;static unsigned destroys=0;static bool reject_initial=false;
static VKAPI_ATTR VkResult VKAPI_CALL CreateCache(VkDevice,const VkPipelineCacheCreateInfo* info,const VkAllocationCallbacks*,VkPipelineCache* cache){
 initial_sizes.push_back(info->initialDataSize);if(reject_initial && info->initialDataSize){reject_initial=false;return VK_ERROR_UNKNOWN;}
 if(info->initialDataSize)driver_bytes.assign(static_cast<const std::uint8_t*>(info->pInitialData),static_cast<const std::uint8_t*>(info->pInitialData)+info->initialDataSize);
 *cache=reinterpret_cast<VkPipelineCache>(std::uintptr_t(21));return VK_SUCCESS;
}
static bool force_incomplete=false;
static VKAPI_ATTR VkResult VKAPI_CALL GetData(VkDevice,VkPipelineCache,std::size_t* size,void* data){
 if(std::this_thread::get_id()==main_thread)query_on_main=true;
 if(!data){*size=driver_bytes.size();return VK_SUCCESS;}
 const auto n=std::min(*size,driver_bytes.size());std::memcpy(data,driver_bytes.data(),n);*size=n;return force_incomplete?VK_INCOMPLETE:VK_SUCCESS;
}
static VKAPI_ATTR void VKAPI_CALL DestroyCache(VkDevice,VkPipelineCache,const VkAllocationCallbacks*){++destroys;}
PFN_vkCreatePipelineCache vkCreatePipelineCache=CreateCache;PFN_vkGetPipelineCacheData vkGetPipelineCacheData=GetData;PFN_vkDestroyPipelineCache vkDestroyPipelineCache=DestroyCache;
namespace eot::nx { bool PixelSpecializationEnabled(){return false;} }
#include "actual-pipeline-manager.inc"
struct Image {bool good=true,isDepth=false,needsClear=false;u32 sampleCount=1,arraySize=1,depth=1,width=957,height=540;bool valid()const{return good;}};
struct GuestTexture {u32 va=44;bool resolveOwned=true,resolveProvisional=false,uploaded=true;u32 resolvedMipMask=1;u64 lastResolvedFrame=8,resolvedOwnSerial=5,contentSerial=5;Image host;};
struct VideoState {u64 guest_frames=9;std::unordered_map<u32,std::shared_ptr<GuestTexture>> textures;};
static bool accept_nonzero=true;static u32 ordinary_queries=0,flushed=0;
static GuestTexture* GetGuestTextureWords(VideoState& s,u32 va,const u32(&f)[6]){++ordinary_queries;if(!(f[0]|f[1]|f[2]|f[3]|f[4]|f[5]) || !accept_nonzero)return nullptr;auto it=s.textures.find(va);return it==s.textures.end()?nullptr:it->second.get();}
static bool DiagShouldLog(u32,u32*){return false;}static void FlushAliasCopy(VideoState&,GuestTexture&){++flushed;}
#include "actual-present-choice.inc"
static auto read_file(const std::filesystem::path& p){std::ifstream f(p,std::ios::binary);return std::vector<std::uint8_t>((std::istreambuf_iterator<char>(f)),{});}
int main(int argc,char**argv){
 check(eot::nx::ObservedPipelineName()=="pso_drawn_switch_5ef77fafb1e24628.csv");
 check(eot::nx::kPipelineCacheId!=eot::nx::kObservedPipelineId);
 check(argc==2);test_root=argv[1];std::filesystem::create_directories(test_root/"cache-native/pso");main_thread=std::this_thread::get_id();
 const auto path=test_root/"cache-native"/(std::string("pipelines-v1-")+eot::nx::kPipelineCacheId.substr(0,16)+"-raw.bin");std::filesystem::remove(path);std::filesystem::remove(path.string()+".tmp");std::filesystem::remove(path.string()+".bak");
 const auto legacy=test_root/"cache-native/pipelines-v1.bin";{std::ofstream f(legacy);f<<"preserve old cache";}
 VkPhysicalDeviceProperties props{};props.vendorID=4318;props.deviceID=123;props.driverVersion=42;for(int i=0;i<16;++i)props.pipelineCacheUUID[i]=i;
 driver_bytes.resize(96);u32 words[4]={32,1,props.vendorID,props.deviceID};std::memcpy(driver_bytes.data(),words,16);std::memcpy(driver_bytes.data()+16,props.pipelineCacheUUID,16);
 const auto dev=reinterpret_cast<VkDevice>(std::uintptr_t(11));
 check(eot::nx::PipelineCacheFor(dev,props)!=VK_NULL_HANDLE);check(initial_sizes.size()==1 && initial_sizes.back()==0);
 check(eot::nx::PipelineCacheFor(dev,props)!=VK_NULL_HANDLE);check(initial_sizes.size()==1);
 check(eot::nx::PipelineCacheFor(reinterpret_cast<VkDevice>(std::uintptr_t(12)),props)==VK_NULL_HANDLE);
 std::vector<std::string> rows{"one,two","three,four"};const auto csv=(test_root/"cache-native/pso/worker.csv").string();std::filesystem::remove(csv);
 eot::nx::QueuePipelineRecords(csv,"column1,column2",rows);check(rows.empty());
 rows={"five,six"};eot::nx::QueuePipelineRecords(csv,"column1,column2",rows);check(rows.empty());
 eot::nx::PipelineCacheBuilt(dev,false);eot::nx::PipelineCacheBuilt(dev,true);eot::nx::ShutdownPipelineCache(dev);
 check(destroys==1 && !query_on_main);const auto cached=read_file(path);check(cached.size()==80+96);
 eot::nx::PipelineCacheHeader h{};std::memcpy(&h,cached.data(),80);check(eot::nx::ValidCacheHeader(h,h,cached.size()));check(eot::nx::ValidCachePayload(h,std::span(cached).subspan(80)));
 const auto csv_bytes=read_file(csv);check(std::string(csv_bytes.begin(),csv_bytes.end())=="column1,column2\none,two\nthree,four\nfive,six\n");
 check(eot::nx::PipelineCacheFor(dev,props)!=VK_NULL_HANDLE);check(initial_sizes.back()==96);eot::nx::ShutdownPipelineCache(dev);check(destroys==2);
 reject_initial=true;check(eot::nx::PipelineCacheFor(dev,props)!=VK_NULL_HANDLE);check(initial_sizes[initial_sizes.size()-2]==96 && initial_sizes.back()==0);eot::nx::ShutdownPipelineCache(dev);
 {auto data=cached;data.back()^=1;std::ofstream f(path,std::ios::binary);f.write(reinterpret_cast<const char*>(data.data()),data.size());}
 check(eot::nx::PipelineCacheFor(dev,props)!=VK_NULL_HANDLE);check(initial_sizes.back()==0);eot::nx::ShutdownPipelineCache(dev);
 // VK_INCOMPLETE never replaces a prior cache.
 {std::ofstream f(path,std::ios::binary);f.write(reinterpret_cast<const char*>(cached.data()),cached.size());}
 check(eot::nx::PipelineCacheFor(dev,props)!=VK_NULL_HANDLE);force_incomplete=true;eot::nx::PipelineCacheBuilt(dev,true);eot::nx::ShutdownPipelineCache(dev);check(read_file(path)==cached);force_incomplete=false;
 // Repeated publication must work on a filesystem that rejects replacing rename.
 check(eot::nx::PipelineCacheFor(dev,props)!=VK_NULL_HANDLE);driver_bytes.back()^=0x55;
 eot::nx::PipelineCacheBuilt(dev,true);eot::nx::ShutdownPipelineCache(dev);
 check(read_file(path)!=cached);check(read_file(path.string()+".bak")==cached);
 {auto data=read_file(path);data.back()^=1;std::ofstream f(path,std::ios::binary);f.write(reinterpret_cast<const char*>(data.data()),data.size());}
 check(eot::nx::PipelineCacheFor(dev,props)!=VK_NULL_HANDLE);check(initial_sizes.back()==96);check(driver_bytes.back()==cached.back());eot::nx::ShutdownPipelineCache(dev);
 std::filesystem::remove(path);check(eot::nx::PipelineCacheFor(dev,props)!=VK_NULL_HANDLE);check(initial_sizes.back()==96);eot::nx::ShutdownPipelineCache(dev);
 for(std::size_t bit=0;bit<cached.size()*8;++bit){auto data=cached;data[bit/8]^=1u<<(bit%8);eot::nx::PipelineCacheHeader corrupt{};std::memcpy(&corrupt,data.data(),80);check(!eot::nx::ValidCacheHeader(corrupt,h,data.size()) || !eot::nx::ValidCachePayload(corrupt,std::span(data).subspan(80)));}
 for(std::size_t size=0;size<cached.size();++size)check(!eot::nx::ValidCacheHeader(h,h,size));
 auto huge=h;huge.bytes=0xffffffffu;check(!eot::nx::ValidCacheHeader(huge,h,std::uint64_t(80)+huge.bytes));
 const std::array<std::uint8_t,9> crc_test{'1','2','3','4','5','6','7','8','9'};check(eot::nx::CacheChecksum(crc_test)==0xe3069283u);
 for(u64 dirty:{0,63,64,65})for(u64 saved:{0,1,64})for(u64 now:{499,500,1999,2000,29999,30000})for(u64 build:{0,1,500,31000}){
  const bool expected=dirty>saved && now>=build && now-build>=500 && now>=2000 && (dirty-saved>=64 || now>=30000);
  check(eot::nx::CacheSaveDue(dirty,saved,now,build,0)==expected);
 }
 u32 fetch[6]{};
 for(unsigned flags=0;flags<1024;++flags)for(unsigned age=0;age<4;++age){
  VideoState state;auto t=std::make_shared<GuestTexture>();state.textures[44]=t;
  t->resolveOwned=!(flags&1);t->resolveProvisional=flags&2;t->uploaded=!(flags&4);t->resolvedMipMask=flags&8?0:1;
  t->host.good=!(flags&16);t->host.isDepth=flags&32;t->host.needsClear=flags&64;t->host.sampleCount=flags&128?4:1;
  t->host.arraySize=flags&256?2:1;t->host.depth=flags&512?2:1;t->lastResolvedFrame=age==0?8:age==1?7:age==2?9:0;
  check((ChoosePresent(state,44,fetch)==t.get())==(flags==0 && age==0));
 }
 VideoState state;auto t=std::make_shared<GuestTexture>();state.textures[44]=t;
 eot_switch_present_recovery=false;check(ChoosePresent(state,44,fetch)==nullptr);eot_switch_present_recovery=true;
 check(ChoosePresent(state,45,fetch)==nullptr);t->va=45;check(ChoosePresent(state,44,fetch)==nullptr);t->va=44;
 t->contentSerial=6;check(ChoosePresent(state,44,fetch)==nullptr);t->contentSerial=5;
 state.guest_frames=0;check(ChoosePresent(state,44,fetch)==nullptr);state.guest_frames=9;
 fetch[0]=123;accept_nonzero=false;check(ChoosePresent(state,44,fetch)==nullptr);accept_nonzero=true;check(ChoosePresent(state,44,fetch)==t.get());
 check(ordinary_queries==4103);check(flushed==2);
 {std::ifstream f(legacy);std::string text;std::getline(f,text);check(text=="preserve old cache");}
 std::cout<<"PASS: "<<assertions<<" pipeline cache/worker/file/present cases\n";
}
