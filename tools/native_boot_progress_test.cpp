// SPDX-License-Identifier: GPL-3.0-or-later
#include "boot_progress.h"
#include "boot_progress_geometry.h"
#include <atomic>
#include <chrono>
#include <fstream>
#include <iostream>
#include <memory>
#include <mutex>
#include <string>
#include <vector>
static unsigned cases=0;static void check(bool x){++cases;if(!x){std::cerr<<"FAIL "<<cases<<'\n';std::exit(2);}}
static int budget_value=6000;static long long fake_ms=0;
struct TestClock{using time_point=std::chrono::steady_clock::time_point;static time_point now(){return time_point(std::chrono::milliseconds(fake_ms));}};
#define REXCVAR_GET(name) budget_value
#define EOT_INFO(...) ((void)0)
static std::vector<std::string> events;static bool pending=false,acquire_ok=true,present_ok=true,missing_cmd=false;
static unsigned creates=0,destroys=0;
namespace plume {
struct RenderTexture{};struct RenderFramebuffer{};
enum class RenderTextureLayout{COLOR_WRITE,PRESENT};enum class RenderBarrierStage{GRAPHICS};
struct RenderTextureBarrier{RenderTextureBarrier(RenderTexture*,RenderTextureLayout){}};
struct RenderColor{RenderColor(float,float,float,float){}};struct RenderRect{int left,top,right,bottom;RenderRect()=default;RenderRect(int l,int t,int r,int b):left(l),top(t),right(r),bottom(b){}};
struct RenderCommandFence{RenderCommandFence(){++creates;}~RenderCommandFence(){check(!pending);++destroys;}};
struct RenderCommandSemaphore{RenderCommandSemaphore(){++creates;}~RenderCommandSemaphore(){check(!pending);++destroys;}};
struct RenderCommandList{
 RenderCommandList(){++creates;}~RenderCommandList(){check(!pending);++destroys;}
 void begin(){check(!pending);events.push_back("begin");}void end(){events.push_back("end");}
 void barriers(RenderBarrierStage,const RenderTextureBarrier*,unsigned n){check(n==1);events.push_back("barrier");}
 void setFramebuffer(RenderFramebuffer*){events.push_back("framebuffer");}
 void clearColor(unsigned,const RenderColor&,const RenderRect* r=nullptr,unsigned n=0){if(r){check(n>0&&n<=1024);for(unsigned i=0;i<n;++i)check(r[i].left>=0&&r[i].right<=1280&&r[i].top>=0&&r[i].bottom<=720);}events.push_back("clear");}
};
struct Queue{
 std::unique_ptr<RenderCommandList> createCommandList(){return missing_cmd?nullptr:std::make_unique<RenderCommandList>();}
 void waitForCommandFence(RenderCommandFence*){check(pending);pending=false;events.push_back("wait");}
 void executeCommandLists(const RenderCommandList**,unsigned n,RenderCommandSemaphore**,unsigned a,RenderCommandSemaphore**,unsigned b,RenderCommandFence*){check(!pending&&n==1&&a==1&&b==1);pending=true;events.push_back("submit");}
};
struct Device{std::unique_ptr<RenderCommandFence> createCommandFence(){return std::make_unique<RenderCommandFence>();}std::unique_ptr<RenderCommandSemaphore> createCommandSemaphore(){return std::make_unique<RenderCommandSemaphore>();}};
struct Swap{
 RenderTexture texture;bool acquireTexture(RenderCommandSemaphore*,std::uint32_t* image){check(!pending);*image=0;events.push_back("acquire");return acquire_ok;}
 RenderTexture* getTexture(unsigned){return &texture;}unsigned getWidth(){return 1280;}unsigned getHeight(){return 720;}
 bool present(unsigned,RenderCommandSemaphore**,unsigned n){check(pending&&n==1);events.push_back("present");return present_ok;}
};
}
namespace eot::gpu {
struct State{
 std::mutex mutex;std::atomic<bool> ready{true},shutting_down{false};
 std::unique_ptr<plume::Queue> queue=std::make_unique<plume::Queue>();std::unique_ptr<plume::Device> device=std::make_unique<plume::Device>();
 std::unique_ptr<plume::Swap> swap_chain=std::make_unique<plume::Swap>();
 std::vector<std::unique_ptr<plume::RenderFramebuffer>> swap_framebuffers;
 std::vector<std::unique_ptr<plume::RenderCommandSemaphore>> render_semaphores;
};State&state(){static State s;return s;}
}
#include "actual-boot-progress.inc"
int main(int argc,char** argv){
 using namespace eot::nx;
 for(std::uint64_t limit:{0u,1u,6u,6000u,60000u})for(std::uint64_t elapsed=0;elapsed<=60001;++elapsed)check(PrewarmBudget{limit}.Continue(elapsed)==(!limit||elapsed<limit));
 for(unsigned w:{0u,32u,64u,320u,1280u,1920u})for(unsigned h:{0u,32u,64u,240u,720u,1080u})for(unsigned n:{0u,4096u,99999u}) {
  auto g=BuildBootProgress(w,h,n,7500,6000);check(g.count<=1024);for(unsigned i=0;i<g.count;++i){auto r=g.ink[i];check(r.left>=0&&r.top>=0&&r.right<=int(w)&&r.bottom<=int(h)&&r.left<r.right&&r.top<r.bottom);}
 }
 auto&s=eot::gpu::state();s.swap_framebuffers.push_back(std::make_unique<plume::RenderFramebuffer>());s.render_semaphores.push_back(std::make_unique<plume::RenderCommandSemaphore>());
 check(PrewarmContinue(0));BeginBootProgress();check(pending);auto entries=events.size();fake_ms=100;check(PrewarmContinue(1)&&events.size()==entries);fake_ms=250;check(PrewarmContinue(2));check(events[entries]=="wait");fake_ms=6000;check(!PrewarmContinue(3));EndBootProgress();check(!pending);check(PrewarmContinue(4));
 acquire_ok=false;BeginBootProgress();check(!pending);check(PrewarmContinue(0));EndBootProgress();acquire_ok=true;
 missing_cmd=true;BeginBootProgress();check(!pending);EndBootProgress();missing_cmd=false;
 budget_value=0;BeginBootProgress();fake_ms+=600000;check(PrewarmContinue(4096));EndBootProgress();check(!pending);
 present_ok=false;BeginBootProgress();check(pending);EndBootProgress();check(!pending);present_ok=true;
 check(creates==destroys+1); // VideoState's per-image semaphore remains alive.
 if(argc==2){auto g=BuildBootProgress(1280,720,420,2750,6000);std::ofstream f(argv[1]);f<<"[";for(unsigned i=0;i<g.count;++i){if(i)f<<',';auto r=g.ink[i];f<<'['<<r.left<<','<<r.top<<','<<r.right<<','<<r.bottom<<']';}f<<"]";}
 std::cout<<"PASS: "<<cases<<" actual startup budget/geometry/submission/fence/lifetime cases\n";
}
