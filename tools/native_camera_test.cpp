// Executes the actual adapted surface scale/allocation + original viewport/mirror.
#include "camera-prelude.inc"
int main(){
 unsigned checks=0;auto ck=[&](bool okay){++checks;if(!okay){std::cerr<<"FAIL "<<checks<<'\n';std::abort();}};
 for(float base:{540.f/632,720.f/632,1.f,2.f})
 for(int pip:{25,50,100})
 for(float factor:{1.f,.75f,.5f})
 for(auto size:{std::pair{1120u,632u},{560u,316u},{280u,158u},{140u,79u},{1024u,1024u},
                {902u,509u},{456u,257u},{436u,246u},{128u,128u}})
 for(bool depth:{false,true}) {
  renderScale=base;pipPercent=pip;cameraScale=factor;requestedSize=512;
  GuestSurface s{};s.width=size.first;s.height=size.second;s.isDepth=depth;
  s.colorFormat=5;s.msaaSamples=1;
  const bool camera=IsTextureCameraShape(s);
  const float old=ReferenceSurfaceRenderScale(s),now=SurfaceRenderScale(s);
  ck(now==(camera?old*factor:old));
  u32 aw,ah,bw,bh;HostAllocationSize(s,aw,ah);ReferenceHostAllocationSize(s,bw,bh);
  ck(aw==bw&&ah==bh); // Keep the same padded buckets, change their pixel scale.
  if(s.width==1120&&s.height==632)ck(now==base);
  if(depth&&s.width==1024&&s.height==1024)ck(now==.5f);
  const auto width=ScaleDimBy(aw,now),height=ScaleDimBy(ah,now);
  ck(width>0&&height>0);
  Targets t;t.width=s.width;t.height=s.height;t.scale=now;
  DeviceView dv;dv.words[dev::kVteControl]=0;
  dv.words[dev::kWindowScissorTL]=0;dv.words[dev::kWindowScissorBR]=(s.height<<16)|s.width;
  dv.words[dev::kScreenScissorTL]=0;dv.words[dev::kScreenScissorBR]=(s.height<<16)|s.width;
  auto vp=ComputeViewport(dv,t,0,0);
  ck(vp.vp.width>0&&vp.vp.height>0&&vp.vp.width<=width+1&&vp.vp.height<=height+1);
  ck(vp.scissor.left>=0&&vp.scissor.top>=0&&vp.scissor.right<=i32(width)&&vp.scissor.bottom<=i32(height));
  GuestTexture texture;texture.width=s.width;texture.height=s.height;
  texture.host.width=ScaleDimBy(texture.width,now);texture.host.height=ScaleDimBy(texture.height,now);
  ck(MirrorAtScale(texture,now));
 }
 renderScale=720.f/632;pipPercent=50;requestedSize=512;
 GuestSurface wide{};wide.width=902;wide.height=509;wide.msaaSamples=1;wide.colorFormat=5;
 u32 w,h;cameraScale=1;HostAllocationSize(wide,w,h);ck(ScaleDimBy(w,SurfaceRenderScale(wide))==1276);
 cameraScale=.75f;ck(ScaleDimBy(w,SurfaceRenderScale(wide))==957);
 cameraScale=.5f;ck(ScaleDimBy(w,SurfaceRenderScale(wide))==638);
 std::cout<<"PASS: "<<checks<<" actual secondary camera allocation/scale/viewport/scissor/mirror cases\n";
}
