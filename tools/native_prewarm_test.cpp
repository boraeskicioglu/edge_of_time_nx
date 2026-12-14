// SPDX-License-Identifier: GPL-3.0-or-later
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <shared_mutex>
#include <mutex>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>
using u32=std::uint32_t;using u64=std::uint64_t;
#define EOT_INFO(...) ((void)0)
struct PipelineState{u64 key=0;};struct PsoRecord{PipelineState state;};struct PsoCsvLayout{};
enum class PsoBuildResult{Built,Existing,Skipped,Failed};enum class PsoSource{LocalCsv};
struct Entry{bool used=false;};struct Cache{std::shared_mutex mutex;std::unordered_map<u64,Entry> map;bool capture=false;};
struct VideoState{bool ready=true,device=true;};
static Cache c;static VideoState s;static std::string folder;static bool enabled=true,prewarm=true;static unsigned configure=0;static std::vector<u64> built;
Cache& cache(){return c;}VideoState& state(){return s;}void PsoCaptureConfigure(){++configure;}std::string PsoDir(){return folder;}
namespace eot::nx{bool PipelineCacheEnabled(){return enabled;}bool PipelinePrewarmEnabled(){return prewarm;}std::string ObservedPipelineName(){return "pso_drawn_switch_test.csv";}}
static bool PsoCsvParseHeader(const char* line,PsoCsvLayout*){return (std::string(line)=="key\n" || std::string(line)=="key\r\n");}
static bool PsoRecordFromCsv(PsoCsvLayout,const char* line,PsoRecord* r){char* end=nullptr;r->state.key=std::strtoull(line,&end,10);return end!=line && (*end=='\n'||*end=='\r'||*end==0);}
static u64 HashPipelineState(PipelineState p){return p.key;}
static PsoBuildResult BuildPipelineFromRecord(VideoState&,const PsoRecord& r,PsoSource){built.push_back(r.state.key);c.map[r.state.key]={};return static_cast<PsoBuildResult>(r.state.key%4);}
#include "boot_progress.h"
static std::uint32_t max_rows=0xffffffffu;
namespace eot::nx { bool PrewarmContinue(std::uint32_t n){return n<max_rows;} }
#include "actual-prewarm.inc"
static unsigned count=0;void check(bool ok){++count;if(!ok){std::cerr<<"FAIL "<<count<<'\n';std::exit(2);}}
int main(int argc,char** argv){
 check(argc==2);folder=argv[1];std::filesystem::create_directories(folder);const auto path=std::filesystem::path(folder)/eot::nx::ObservedPipelineName();std::filesystem::remove(path);
 s.ready=false;PsoCachePrecache();check(configure==0);s.ready=true;s.device=false;PsoCachePrecache();check(configure==0);s.device=true;
 PsoCachePrecache();check(configure==1 && built.empty() && c.capture);
 {std::ofstream f(path);f<<"key\n0\n1\n2\n3\n0\n4\n5\n6\n7\ninvalid\n";}
 PsoCachePrecache();check(built==std::vector<u64>({0,1,2,3,4,5,6,7}));for(auto& [key,e]:c.map)check(!e.used);
 built.clear();prewarm=false;PsoCachePrecache();check(built.empty() && c.capture);prewarm=true;enabled=false;PsoCachePrecache();check(built.empty() && !c.capture);enabled=true;
 {std::ofstream f(path);f<<"key\n";for(int i=0;i<4100;++i)f<<i<<'\n';}
 PsoCachePrecache();check(built.size()==4096 && built.front()==0 && built.back()==4095);built.clear();
 max_rows=6;PsoCachePrecache();check(built.size()==6 && built.back()==5);built.clear();
 max_rows=0;PsoCachePrecache();check(built.empty());max_rows=0xffffffffu;
 {std::ofstream f(path);f<<"wrong header\n1\n";}PsoCachePrecache();check(built.empty());
 {std::ofstream f(path);f<<"key\n"<<std::string(8192,'1')<<"\n9\n";}PsoCachePrecache();check(built.empty());
 {std::ofstream f(path,std::ios::binary);f.seekp(8*1024*1024);f.put('\0');}PsoCachePrecache();check(built.empty());
 std::cout<<"PASS: "<<count<<" actual boot prewarm/control/bounds cases (CSV/driver adapters mocked)\n";
}
