// Tests actual adapted scale, viewport/present selector and bounded census.
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <map>
#include <random>
#include <string>
#include <tuple>
#include "shadow_scale.h"
#include "gpu_workload.h"
using u32=std::uint32_t;using i32=std::int32_t;using f32=float;
int requestedSize=0;float renderScale=1;std::string filter="bicubic";
#define REXCVAR_GET(x) ::filter
struct Settings { static int ShadowMapSize(){return requestedSize;} };
float RenderScaleFactor(){return renderScale;}
namespace plume {
struct RenderViewport {float x=0,y=0,width=0,height=0,minDepth=0,maxDepth=1;RenderViewport()=default;RenderViewport(float x,float y,float w,float h,float a,float b):x(x),y(y),width(w),height(h),minDepth(a),maxDepth(b){};};
struct RenderRect {i32 left=0,top=0,right=0,bottom=0;RenderRect()=default;RenderRect(i32 a,i32 b,i32 c,i32 d):left(a),top(b),right(c),bottom(d){}};
}
namespace dev { enum {kVteControl,kVportXScale,kVportXOffset,kVportYScale,kVportYOffset,kVportZScale,kVportZOffset,kModeControl,kPolyOffsetFrontOffset,kVtxControl,kWindowScissorTL,kWindowScissorBR,kScreenScissorTL,kScreenScissorBR}; }
struct DeviceView {std::array<u32,32> words{};std::array<float,32> floats{};u32 U32(u32 i)const{return words[i];}float F32(u32 i)const{return floats[i];}};
struct Targets {u32 width=1024,height=1024,colorCount=0;float scale=1;i32 offsetX=0,offsetY=0;};
struct ViewportInfo {plume::RenderViewport vp;plume::RenderRect scissor;float posScale[4]={1,1,1,1},posOffset[4]={};};
struct GuestTexture {u32 width=0,height=0;struct {u32 width=0,height=0;}host;};
constexpr u32 kGuestRenderWidth=1120,kGuestRenderHeight=632;
#include "actual-gpu-budget.inc"
int main(){
 std::uint64_t checks=0;auto ck=[&](bool b){if(!b){std::cerr<<"failure "<<checks<<"\n";std::abort();}++checks;};
 // Every pre-existing size and auto mode retains the original rounding policy.
 for(int size: {-1,0,1,256,511,513,768,1023,1024,1536,2048,4096,8192,16384})
 for(float scale:{0.25f,0.5f,540.f/632,720.f/632,1.5f,2.f,4.f,8.f}) {
  requestedSize=size;renderScale=scale;
  const float want=size>0?float(size)/1024.f:scale;
  ck(ShadowMapTargetScale()==float(std::clamp(i32(std::lround(want)),1,8)));
 }
 requestedSize=512;renderScale=540.f/632;const auto half=ShadowMapTargetScale();ck(half==0.5f);
 ck(ScaleDimBy(1024,half)==512);ck(ScaleDimBy(2048,half)==1024);
 // Atlas quadrants exactly cover the reduced atlas, without gaps or overlaps.
 std::array<int,1024> row{};
 for(int tile=0;tile<2;++tile){int a=ScalePxBy(tile*1024,half),b=ScalePxBy((tile+1)*1024,half);ck(b-a==512);for(int x=a;x<b;++x)++row[x];}
 for(auto n:row)ck(n==1);
 GuestTexture atlas{2048,2048,{1024,1024}};ck(MirrorAtScale(atlas,half));ck(!MirrorAtScale(atlas,1));
 // Execute the real viewport mapper. Guest positions/depth transforms are
 // unchanged; host viewport/scissor and atlas offsets follow the half scale.
 for(u32 mask: {0u,15u,63u})for(int tile=0;tile<4;++tile)for(int partial=0;partial<2;++partial){
  DeviceView d;d.words[dev::kVteControl]=mask;d.words[dev::kVtxControl]=1;
  d.floats[dev::kVportXScale]=512;d.floats[dev::kVportXOffset]=512;
  d.floats[dev::kVportYScale]=-512;d.floats[dev::kVportYOffset]=512;
  d.floats[dev::kVportZScale]=1;d.floats[dev::kVportZOffset]=0;
  u32 a=partial?128:0,b=partial?896:1024;
  d.words[dev::kWindowScissorTL]=d.words[dev::kScreenScissorTL]=a|(a<<16);
  d.words[dev::kWindowScissorBR]=d.words[dev::kScreenScissorBR]=b|(b<<16);
  Targets full;full.offsetX=(tile%2)*1024;full.offsetY=(tile/2)*1024;
  auto v=ComputeViewport(d,full,0,0);Targets reduced=full;reduced.scale=half;reduced.offsetX/=2;reduced.offsetY/=2;
  auto h=ComputeViewport(d,reduced,0,0);
  ck(std::memcmp(v.posScale,h.posScale,sizeof(v.posScale))==0);ck(std::memcmp(v.posOffset,h.posOffset,sizeof(v.posOffset))==0);
  ck(h.vp.x*2==v.vp.x && h.vp.y*2==v.vp.y && h.vp.width*2==v.vp.width && h.vp.height*2==v.vp.height);
  ck(h.vp.minDepth==v.vp.minDepth && h.vp.maxDepth==v.vp.maxDepth);
  ck(h.scissor.left*2==v.scissor.left && h.scissor.right*2==v.scissor.right && h.scissor.top*2==v.scissor.top && h.scissor.bottom*2==v.scissor.bottom);
 }
 float extra[4];filter="bicubic";SelectPresentBlitMode(957,540,1280,720,extra);ck(extra[0]==3);
 filter="bilinear";SelectPresentBlitMode(957,540,1280,720,extra);ck(extra[0]==0);
 SelectPresentBlitMode(1280,720,1280,720,extra);ck(extra[0]==0);
 SelectPresentBlitMode(2560,1440,1280,720,extra);ck(extra[0]==1 && extra[1]==2);
 filter="lanczos";SelectPresentBlitMode(957,540,1280,720,extra);ck(extra[0]==2);
 // Independent reference dictionary: repeated keys, collisions, all UBO modes,
 // large element totals, reset and overflow accounting; no GPU mocks required.
 eot::nx::MainDrawCensus c;using Key=std::tuple<std::uint64_t,std::uint64_t,bool>;
 std::map<Key,std::array<std::uint64_t,4>> ref;std::mt19937 random(0x014025);
 for(int i=0;i<32768;++i){auto n=random()%96;std::uint64_t vs=n/8,ps=n%8;bool add=(n&1)!=0,v=(n&2)!=0,p=(n&4)!=0;auto elems=random();
  c.Add(vs,ps,elems,add,v,p);auto& r=ref[{vs,ps,add}];++r[0];r[1]+=elems;r[2]+=v;r[3]+=p;ck(c.total==u32(i+1));}
 ck(c.overflow==0);std::uint64_t sum=0;u32 unique=0;
 c.Top(256,[&](const auto& r){auto it=ref.find({r.vs,r.ps,r.additive});ck(it!=ref.end());ck((it->second==std::array<std::uint64_t,4>{r.draws,r.elements,r.vertexUniform,r.pixelUniform}));sum+=r.draws;++unique;});
 ck(unique==ref.size() && sum==32768);c.Reset();ck(c.total==0 && c.overflow==0);c.Top(8,[&](const auto&){ck(false);});
 for(u32 i=0;i<300;++i)c.Add(i,i,0,false,false,false);
 sum=0;unique=0;c.Top(256,[&](const auto& r){sum+=r.draws;++unique;});ck(unique==256 && sum==256 && c.overflow==44 && c.total==300);
 c.Add(0,0,5,false,true,true);sum=0;c.Top(256,[&](const auto& r){sum+=r.draws;});ck(c.total==301 && c.overflow==44 && sum==257);
 std::cout<<"PASS: "<<checks<<" GPU budget cases (actual scale/viewport/blit, bounded shader census)\n";
}
