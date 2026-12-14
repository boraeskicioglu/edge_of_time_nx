// SPDX-License-Identifier: GPL-3.0-or-later
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <map>
#include <mutex>
#include <string>
#include <vector>
#include <stdexcept>
#include <plume_render_interface_types.h>
#include "swap_shadow.h"
#include "cache_publish.h"
using u8=std::uint8_t;using u32=std::uint32_t;using u64=std::uint64_t;using i32=std::int32_t;
#define EOT_INFO(...) ((void)0)
#include "actual-swap-helper.inc"
namespace xe {
#include "actual-texture-fetch.inc"
}
namespace Settings {static int forced=16;int Anisotropy(){return forced;}}
namespace eot::nx {static u32 cap=4;u32 AnisotropyCap(){return cap;}}
#include "actual-sampler.inc"
static unsigned cases=0;static void check(bool x){++cases;if(!x){std::cerr<<"FAIL "<<cases<<'\n';std::exit(2);}}
static u32 rnd=1;static u32 random32(){rnd^=rnd<<13;rnd^=rnd>>17;rnd^=rnd<<5;return rnd;}
// The oracle executes the decoded original Swap's guest stores and memcpy.
#include "actual-swap-oracle.inc"
struct FileOps {
 std::map<std::string,std::string> files;int fail=0,crash=0,step=0;
 int event(){++step;if(crash==step)throw std::runtime_error("power cut");return fail==step?EIO:0;}
 bool exists(const std::string& p,int& error){error=0;return files.contains(p);}
 int remove(const std::string& p){if(int e=event())return e;return files.erase(p)?0:ENOENT;}
 int rename(const std::string& a,const std::string& b){if(int e=event())return e;if(!files.contains(a))return ENOENT;if(files.contains(b))return EEXIST;files[b]=files[a];files.erase(a);return 0;}
};
static bool same_nonAF(const plume::RenderSamplerDesc& a,const plume::RenderSamplerDesc& b){return a.addressU==b.addressU&&a.addressV==b.addressV&&a.addressW==b.addressW&&a.minFilter==b.minFilter&&a.magFilter==b.magFilter&&a.mipmapMode==b.mipmapMode&&a.borderColor==b.borderColor&&a.mipLODBias==b.mipLODBias&&a.minLOD==b.minLOD&&a.maxLOD==b.maxLOD;}
int main(){
 for(unsigned seed=0;seed<128;++seed){
  std::vector<u8> a(0x10000),b;for(auto& byte:a)byte=random32();b=a;
  const u32 device=0x1000,front=seed%2?0x8000:device+eot::nx::kSwapShadowOffset;
  // Include counter wrap and cached-header self copy.
  if(seed<2)eot::nx::WriteSwapWord(a.data()+device+eot::nx::kSwapCountOffset,~0u);b=a;
  OriginalSwapBookkeeping(a,device,front);eot::nx::RecordSwapShadow(b.data()+device,b.data()+front);
  // Original memcpy to its transient stack fetch scratch is not a retained device side effect.
  std::copy(b.begin()+0xf080,b.begin()+0xf098,a.begin()+0xf080);check(a==b);
  for(u32 lr:{0u,0x8223cb58u,0x8223cb54u,0x8223cb5cu,0x82120abcu}){
   auto memory=b;const bool expected=front!=device+15232 || lr!=0x8223cb58;
   check(eot::nx::PrepareNativeSwap(memory.data(),device,front,lr)==expected);
   check(eot::nx::ReadSwapWord(memory.data()+device+16952)==eot::nx::ReadSwapWord(b.data()+device+16952)+1u);
  }
 }
 for(u32 dev:{0u,1u,0xfffffff0u,0xffffffffu})for(u32 front:{0u,4u,0xfffffff0u})check(!eot::nx::IsTimeoutResubmit(dev,front,0x8223cb58));
 for(int mask=0;mask<4;++mask)for(int fail=0;fail<7;++fail)for(int crash=0;crash<7;++crash){
  FileOps ops;ops.files["tmp"]="NEW";if(mask&1)ops.files["cache"]="OLD";if(mask&2)ops.files["cache.bak"]="OLDER";ops.fail=fail;ops.crash=crash;bool okay=false;
  try{okay=eot::nx::PublishCache("tmp","cache",ops).okay;}catch(const std::runtime_error&){}
  if(okay)check(ops.files["cache"]=="NEW");
  if(mask)check((ops.files.contains("cache")&&(ops.files["cache"]=="OLD"||ops.files["cache"]=="NEW")) || ops.files.contains("cache.bak"));
 }
 FileOps ops;ops.files["cache"]="OLD";ops.files["tmp"]="NEW";check(eot::nx::PublishCache("tmp","cache",ops).okay);check(ops.files["cache.bak"]=="OLD");ops.files["tmp"]="NEWER";check(eot::nx::PublishCache("tmp","cache",ops).okay);check(ops.files["cache"]=="NEWER"&&ops.files["cache.bak"]=="NEW");
 for(u32 f=0;f<4096;++f){
  u32 words[6];for(auto& word:words)word=random32();
  const bool mipmapped=f&1,synth=f&2;Settings::forced=std::array<int,5>{0,1,2,4,16}[f%5];
  auto ref=ReferenceDecodeSampler(words,mipmapped,synth);
  for(u32 limit:{1u,2u,4u,8u,16u}){
   eot::nx::cap=limit;auto got=DecodeSamplerFromFetch(words,mipmapped,synth);
   check(got.maxAnisotropy<=limit);check(got.anisotropyEnabled==(got.maxAnisotropy>1));
   // Disabling AF may restore the original point mip mode. All LOD/clamp/
   // border/filter values are otherwise exactly the original native decoder.
   if(limit==1){auto normalized=got;normalized.mipmapMode=ref.mipmapMode;check(same_nonAF(normalized,ref));}
   else check(same_nonAF(got,ref));
   if(limit==16)check(got.maxAnisotropy==ref.maxAnisotropy&&got.anisotropyEnabled==ref.anisotropyEnabled);
  }
 }
 std::cout<<"PASS: "<<cases<<" original PPC Swap/timeout, cache publication/crash and actual sampler cases\n";
}
