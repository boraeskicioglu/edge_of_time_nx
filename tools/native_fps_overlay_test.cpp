// Execute the actual FPS sampler/rasterizer and native clear calls.
#include "fps_meter.h"
#include "fps_overlay.h"
#include <vector>
#include <cassert>
#include <cstdio>
#include <cstring>
static bool enabled=true;static unsigned presentations=0;
#define REXCVAR_GET(x) enabled
namespace plume{
struct RenderRect{int32_t left,top,right,bottom;RenderRect()=default;RenderRect(int l,int t,int r,int b):left(l),top(t),right(r),bottom(b){}};
struct RenderColor{float r,g,b,a;RenderColor(float red,float green,float blue,float alpha):r(red),g(green),b(blue),a(alpha){}};
struct Event{RenderColor color;std::vector<RenderRect>rects;};
struct RenderCommandList{std::vector<Event>events;void clearColor(uint32_t slot,RenderColor c,const RenderRect*r,uint32_t n){assert(slot==0&&r&&n>0);events.push_back({c,{r,r+n}});}};
}
namespace eot::nx{void RendererPresented(){++presentations;}}
#include "actual-fps-overlay.inc"
int main(){using namespace eot::nx;unsigned cases=0;
 for(int rate:{10,15,20,24,30,60,120}){FpsMeter m;assert(m.Tenths(0,1)<0);const double ms=1000.0/120000;m.Presented(0,ms,true);
  uint64_t tick=0;for(unsigned n=0;n<rate*2;++n){tick+=120000/rate;m.Presented(tick,ms,true);}
  assert(m.Tenths(tick,ms)==rate*10);++cases;
  assert(m.Tenths(tick+360000,ms)==-1);m.Presented(tick+360000,ms,true);assert(m.Tenths(tick+360000,ms)<0);++cases;
  m.Presented(tick+360001,ms,false);assert(m.Tenths(tick+360001,ms)<0);++cases;
 }
 FpsMeter m;m.Presented(1000,1,true);m.Presented(1500,1,true);assert(m.Tenths(1500,1)==20);++cases;
 m.Presented(1400,1,true);assert(m.Tenths(1400,1)<0);++cases;
 m.Presented(1400,1,true);assert(m.Tenths(1400,1)<0);++cases;
 m.Presented(2000,0,true);assert(m.Tenths(2000,1)<0);++cases;
 m.Presented(2000,NAN,true);assert(m.Tenths(2000,1)<0);++cases;
 for(unsigned w:{1,13,32,160,640,1280,1920})for(unsigned h:{1,13,40,360,540,720,1080})for(int t:{-1,0,9,99,100,299,300,1200,9999}){
  auto hud=BuildFpsHud(w,h,t);assert(hud.count<=hud.ink.size()&&hud.text.back()==0);
  for(unsigned i=0;i<hud.count;++i){auto r=hud.ink[i];assert(r.left>=12&&r.top>=12&&r.right>r.left&&r.bottom>r.top&&r.right<=int(w)&&r.bottom<=int(h));}
  ++cases;
 }
 plume::RenderCommandList cmd;FpsPresented(0,1,false);DrawFpsOverlay(&cmd,1280,720,0,1);assert(cmd.events.size()==2);++cases;
 FpsPresented(0,1,true);for(unsigned n=1;n<=20;++n)FpsPresented(n*50,1,true);
 cmd.events.clear();DrawFpsOverlay(&cmd,1280,720,1000,1);assert(cmd.events.size()==2&&std::strcmp(cached.text.data(),"FPS 20.0")==0);++cases;
 assert(cmd.events[0].color.r==0&&cmd.events[1].color.r==1&&cmd.events[0].rects.size()==1&&cmd.events[1].rects.size()==cached.count);++cases;
 enabled=false;auto before=cmd.events.size();DrawFpsOverlay(&cmd,1280,720,1050,1);assert(cmd.events.size()==before);enabled=true;++cases;
 DrawFpsOverlay(nullptr,1280,720,1050,1);DrawFpsOverlay(&cmd,0,0,1050,1);assert(cmd.events.size()==before);++cases;
 cmd.events.clear();DrawFpsOverlay(&cmd,1280,720,4000,1);assert(std::strcmp(cached.text.data(),"FPS --.-")==0);++cases;
 assert(presentations==21);
 // Preview data comes from the actual native clear calls.
 cmd.events.clear();DrawFpsOverlay(&cmd,1280,720,1000,1);
 std::puts("HUD_JSON_BEGIN");std::printf("{\"text\":\"%s\",\"events\":[",cached.text.data());
 for(unsigned e=0;e<cmd.events.size();++e){if(e)std::printf(",");auto& event=cmd.events[e];std::printf("{\"white\":%s,\"rects\":[",event.color.r==1?"true":"false");
  for(unsigned i=0;i<event.rects.size();++i){if(i)std::printf(",");auto r=event.rects[i];std::printf("[%d,%d,%d,%d]",r.left,r.top,r.right,r.bottom);}std::printf("]}");}
 std::puts("]}");std::puts("HUD_JSON_END");
 std::printf("PASS: %u actual FPS/HUD cases; sampling, failed presents, pauses, reset, clipping and two native batched clear calls\n",cases);
}
