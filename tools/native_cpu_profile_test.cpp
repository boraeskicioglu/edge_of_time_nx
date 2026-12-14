#include <atomic>
#include <cassert>
#include <cstdint>
#include <iostream>
#include "profile_window.h"
#include "gpu_workload.h"
#define EOT_INFO(...) ((void)0)
#include "actual-gpu-workload.inc"
int main(){
 unsigned cases=0;auto ck=[&](bool b){++cases;assert(b);};
 for(std::uint64_t frequency:{1ull,1000ull,19200000ull,1000000000ull})
 for(std::uint64_t start:{0ull,1ull,1000000000000ull,18446744073709551600ull}) {
  eot::nx::ProfileWindow p;
  for(unsigned n=0;n<64;++n){ck(!p.Update(false,true,start+n,frequency));ck(!p.Update(true,false,start+n,frequency));}
  ck(!p.started);ck(p.Update(true,true,start,frequency));ck(p.started && !p.done);
  for(unsigned second=0;second<30;++second)ck(p.Update(true,true,start+second*frequency,frequency));
  ck(p.Update(true,true,start+30*frequency-1,frequency));ck(!p.Update(true,true,start+30*frequency,frequency));
  ck(p.done);ck(!p.Update(true,true,start+31*frequency,frequency));
 }
 eot::nx::ProfileWindow zero;ck(!zero.Update(true,true,0,0));ck(!zero.started);
 ck(!EotSwitchPerfSceneReady());
 for(unsigned i=0;i<4095;++i){eot::nx::NoteMainSceneDraw(1,2,3,false,false,false);ck(!EotSwitchPerfSceneReady());}
 eot::nx::ReportMainSceneDraws();ck(!EotSwitchPerfSceneReady());
 for(unsigned i=0;i<4095;++i)eot::nx::NoteMainSceneDraw(1,2,3,false,false,false);
 ck(!EotSwitchPerfSceneReady());eot::nx::NoteMainSceneDraw(1,2,3,false,false,false);ck(EotSwitchPerfSceneReady());
 eot::nx::ReportMainSceneDraws();ck(EotSwitchPerfSceneReady());
 std::cout<<"PASS: "<<cases<<" CPU sampling window/scene trigger cases\n";
}
