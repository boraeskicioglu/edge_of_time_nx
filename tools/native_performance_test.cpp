// Actual captured texture lookup and GPU timing entry points, with recording resources.
#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>
using u8=uint8_t;using u32=uint32_t;using u64=uint64_t;
#define EOT_INFO(...) ((void)0)
#define EOT_WARN(...) ((void)0)
#define EOT_DEBUG(...) ((void)0)
#define REXCVAR_GET(x) (x)
static int cases=0;
static void check(bool ok) {if(!ok){std::puts("FAIL actual performance regression");std::exit(1);}++cases;}
struct be_u32 {u32 bits{};operator u32() const{return std::byteswap(bits);}be_u32& operator=(u32 v){bits=std::byteswap(v);return *this;}};
namespace obj {constexpr u32 kTextureFetch=0x1C;}
namespace mem {
std::array<be_u32,6> header;
std::vector<u8> original_bytes;
bool readable=true;
template<class T>T*at(u32 va){return readable && va==0x10000+obj::kTextureFetch ? reinterpret_cast<T*>(header.data()):nullptr;}
}
namespace xe {
namespace TextureSign {constexpr u32 kGamma=1;}
struct xe_gpu_texture_fetch_t {u32 sign_x;u32 a,b,c,d,e;};
}
struct HostTexture {std::unique_ptr<int> texture;bool isDepth=false;bool valid()const{return bool(texture);}};
struct GuestTexture {
 u32 va{},fetch[6]{},format{},dimension{},width{},height{},depth{},mipLevels{},baseAddress{},mipAddress{};
 u64 bindingGeneration=1;bool tiled{},gammaSigned{},resolveOwned{};HostTexture host;
};
struct TextureInfo {
 u32 width{},height{},depth{},format{},dimension{},mip_min_level{},mip_max_level{};bool is_tiled{};
 struct Memory {u32 base_address{},mip_address{};} memory;
 u32 mip_levels()const{return mip_max_level+1;}
 static bool Prepare(const xe::xe_gpu_texture_fetch_t &f,TextureInfo*o){o->width=f.b&0x1FFF;o->height=f.b>>13;
  o->depth=0;o->format=f.a&0x3F;o->dimension=2;o->memory.base_address=f.a&~0x3F;return true;}
};
struct VideoState;
bool eot_switch_gpu_categories=false,eot_switch_gpu_reset_used=true;
namespace plume {
struct RenderQueryPool {std::array<bool,8192> initialized{},written{};};
struct RenderCommandList {
 std::vector<u32> resets,writes;
 void resetQueryPool(RenderQueryPool*p,u32 first,u32 count){check(first+count<=8192);resets.push_back(count);
  for(u32 i=first;i<first+count;i++){p->initialized[i]=true;p->written[i]=false;}}
 void writeTimestamp(RenderQueryPool*p,u32 i){check(i<8192&&p->initialized[i]&&!p->written[i]);p->written[i]=true;writes.push_back(i);}
};
struct Device {struct Caps {bool queryPools=true;};Caps getCapabilities(){return {};}
 std::unique_ptr<RenderQueryPool>createQueryPool(u32 count){check(count==8192);return std::make_unique<RenderQueryPool>();}};
}
struct VideoState {std::unordered_map<u32,std::shared_ptr<GuestTexture>> textures;std::atomic<u64> texture_generation{0};u64 guest_frames=0;
 std::unique_ptr<plume::Device>device=std::make_unique<plume::Device>();};
std::unordered_map<u32,TextureInfo> &infos(){static std::unordered_map<u32,TextureInfo>v;return v;}
u32 InfoWidth(const TextureInfo&i){return i.width+1;}u32 InfoHeight(const TextureInfo&i){return i.height+1;}u32 InfoDepth(const TextureInfo&i){return i.depth+1;}
int parks=0,borrower_releases=0,alias_flushes=0;
void ParkHostTexture(VideoState&,HostTexture&t){++parks;t.texture.reset();}
void TextureReleaseBorrower(VideoState&,GuestTexture&){++borrower_releases;}
void FlushAliasDependents(VideoState&,GuestTexture&){++alias_flushes;}
void SurfacesReleaseMirror(VideoState&,GuestTexture&){}
bool CreateHostImage(VideoState&,GuestTexture&t,const TextureInfo&){t.host.texture=std::make_unique<int>(42);return true;}
bool DiagShouldLog(u32,u32*n){*n=0;return false;}
GuestTexture *GetGuestTextureWords(VideoState&,u32,const u32 (&)[6],bool);
constexpr u32 kQueryCount=8192,kNumFrames=2,kGpuCatOther=0;
struct SlotTiming {std::unique_ptr<plume::RenderQueryPool>pool;std::vector<u32>journal;std::vector<std::string>tags;
 bool diag=false,categories=false;u32 used=0;bool pending=false;};
SlotTiming g_slots[2];u32 g_active_slot=0,g_cat=0;bool g_supported=true,g_open=false;std::string g_diag_tag;
int diagnostic_frame=0;
struct Settings {static int DiagFrame(){return diagnostic_frame;}};
bool GpuTimingDiagActive(const VideoState &s);
#include "actual-performance.inc"
int main(){
 VideoState s;
 // Lookup a queued descriptor after its live guest header is zeroed or repurposed.
 for(u32 i=0;i<1024;i++) {
  const u32 words[6]={2,0x100000|6,1120-1|((632-1)<<13),i%4096,0,0};
  for(int k=0;k<6;k++)mem::header[k]=words[k];
  u32 captured[6];check(CaptureTextureFetch(0x10000,captured));
  check(std::memcmp(words,captured,sizeof(words))==0);
  std::memset(mem::header.data(),0,sizeof(mem::header));
  auto*t=GetGuestTextureWords(s,0x10000,captured,true);
  check(t&&t->host.valid()&&t->width==1120&&t->height==632);
  check(std::memcmp(t->fetch,words,sizeof(words))==0);
  check(GetGuestTexture(s,0x10000,true)==nullptr); // Old live-header replay would miss it.
  t->resolveOwned=true;
  u32 changed[6];std::memcpy(changed,words,sizeof(words));changed[1]=0x200000|6;
  auto*replacement=GetGuestTextureWords(s,0x10000,changed,true);
  check(replacement&&replacement->baseAddress==0x200000);
  check(parks==2*int(i)+1 && borrower_releases==parks && alias_flushes==parks);
  auto*alias=GetGuestTextureWords(s,0x20000,changed,true);
  check(alias!=nullptr); // Ordinary texture has its own storage until resolve ownership is established.
  s.textures.clear();infos().clear();
  // Restore one same-storage mutation path to exercise safe re-creation on the next loop.
  GetGuestTextureWords(s,0x10000,changed,true);
 }
 u32 invalid[6]={};check(!CaptureTextureFetch(0,invalid));check(GetGuestTextureWords(s,0x10000,invalid,true)==nullptr);
 mem::readable=false;check(!CaptureTextureFetch(0x10000,invalid));mem::readable=true;
 // Both fenced recording slots: small -> large detailed capture -> small again.
 const std::array<int,10> mode={0,0,1,1,0,0,1,0,0,0};
 for(u32 slot=0;slot<2;slot++) {
  u32 previous=0;
  for(int frame=0;frame<10;frame++) {
   plume::RenderCommandList cmd;eot_switch_gpu_categories=mode[frame];
   GpuTimingFrameBegin(s,&cmd,slot);
   check(cmd.resets.size()==1&&cmd.resets[0]==(frame==0?8192:std::max(2u,previous)));
   for(u32 cat=1;cat<151;cat++)GpuTimingMark(s,&cmd,cat);
   GpuTimingFrameEnd(&cmd);auto&st=g_slots[slot];
   check(st.pending&&st.used==(mode[frame]?152u:2u)&&st.journal.size()==st.used);
   if(!mode[frame])check(st.journal.back()==kGpuCatOther);
   previous=st.used;s.guest_frames++;
  }
 }
 // Explicit diagnostic frames remain available in normal two-mark mode.
 eot_switch_gpu_categories=false;diagnostic_frame=int(s.guest_frames+1);plume::RenderCommandList diagnostic;
 GpuTimingFrameBegin(s,&diagnostic,0);for(u32 cat=1;cat<31;cat++)GpuTimingMark(s,&diagnostic,cat);
 GpuTimingDiagMark(s,&diagnostic,"draw");GpuTimingFrameEnd(&diagnostic);check(g_slots[0].used==33);
 diagnostic_frame=0;eot_switch_gpu_reset_used=false;eot_switch_gpu_categories=true;
 plume::RenderCommandList reference;GpuTimingFrameBegin(s,&reference,1);GpuTimingMark(s,&reference,40);GpuTimingFrameEnd(&reference);
 check(reference.resets[0]==8192&&g_slots[1].used==3);
 // Use the exact period/delta arithmetic extracted from Collect; large absolute clocks remain integers.
 const double period=1.0;
 #include "actual-timestamp-scale.inc"
 const uint64_t begin=0x8FFFFFFFFFFFFFFFull,end=begin+10000000;
 check(std::abs((end-begin)*timestamp_ms-16.27)<1e-9);
 std::printf("PASS: %d actual capture/replay and query lifecycle assertions; 1024 header mutations, both slots, diagnostic growth/shrink and NVK scale\n",cases);
}
