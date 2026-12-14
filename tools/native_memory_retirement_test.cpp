// Execute the actual adapted cache/fence retirement functions with recording resources.
#include <algorithm>
#include <array>
#include <atomic>
#include <cassert>
#include <cstdint>
#include <memory>
#include <unordered_map>
#include <vector>
#include <cstdio>
using u32=uint32_t;using u64=uint64_t;using f64=double;
static std::vector<int> events;
namespace eot::nx { void ShaderUniformResetFrame(uint32_t){assert(!events.empty() && events.front()==-1);} }
namespace plume {
struct Token {int id;explicit Token(int n):id(n){};virtual ~Token(){events.push_back(id);}};
struct RenderTexture:Token {using Token::Token;u64 bytes=0;};
struct RenderTextureView:Token {using Token::Token;};
struct RenderFramebuffer:Token {using Token::Token;};
struct RenderBuffer:Token {using Token::Token;};
struct RenderCommandList{};struct RenderCommandFence{};
enum class RenderTextureLayout {UNKNOWN};
struct Queue {void waitForCommandFence(RenderCommandFence*) {assert(events.empty());events.push_back(-1);}};
}
namespace eot::gpu {
constexpr u32 kNumFrames=2,kFrameClockRing=8192;
struct HostTexture {
 std::unique_ptr<plume::RenderTexture> texture;
 std::unique_ptr<plume::RenderTextureView> srv,depthView;
 std::vector<std::unique_ptr<plume::RenderTextureView>> mipViews;
 std::vector<std::unique_ptr<plume::RenderFramebuffer>> mipFramebuffers;
 plume::RenderTextureLayout layout=plume::RenderTextureLayout::UNKNOWN;
};
struct VideoState {
 struct PooledHostTexture {HostTexture host;u64 freedFrame=0,bytes=0;};
 struct Framebuffer {std::unique_ptr<plume::RenderFramebuffer> fb;u32 attachmentCount=0;const plume::RenderTexture* attachments[4]{};};
 struct Perf {u32 host_parked=0,pool_size=0;}perf;
 std::vector<PooledHostTexture> host_texture_pool;u64 host_texture_pool_bytes=0,guest_frames=0;
 std::unordered_map<int,Framebuffer> framebuffers;plume::RenderFramebuffer* bound_framebuffer=nullptr;
 std::atomic<u32> frame{0};u32 next_frame=0;plume::RenderCommandList* command_list=nullptr;
 std::unique_ptr<plume::Queue> queue=std::make_unique<plume::Queue>();
 std::unique_ptr<plume::RenderCommandList> command_lists[2];std::unique_ptr<plume::RenderCommandFence> fences[2];
 bool command_list_submitted[2]{};
 std::vector<std::unique_ptr<plume::RenderTexture>> texture_graveyard[2];
 std::vector<std::unique_ptr<plume::RenderTextureView>> view_graveyard[2];
 std::vector<std::unique_ptr<plume::RenderFramebuffer>> framebuffer_graveyard[2];
 std::vector<std::unique_ptr<plume::RenderBuffer>> buffer_graveyard[2];
 f64 frame_clock[kFrameClockRing]{};
 u32 recording_slot()const{return frame.load(std::memory_order_relaxed);}
};
void DestroyHostTexture(VideoState&,HostTexture&);
void ReleaseTextureSRVLocked(VideoState&,HostTexture&){}
u64 HostTextureBytes(const HostTexture& h){return h.texture?h.texture->bytes:0;}
void NoteHostRelease(const plume::RenderTexture*){};void NoteHostRelease(const plume::RenderBuffer*){}
void GpuTimingCollect(VideoState&,u32){assert(events.size()==1&&events[0]==-1);}
void DrainDescriptorSlotsLocked(VideoState& s,u32 n){assert(s.texture_graveyard[n].empty());}
void UploadRingResetFrame(u32){}
#include "actual-retirement.inc"
HostTexture host(int id,u64 bytes) {HostTexture h;h.texture=std::make_unique<plume::RenderTexture>(id);h.texture->bytes=bytes;return h;}
void retire(VideoState& s) {s.next_frame=s.recording_slot();s.command_list_submitted[s.next_frame]=true;AdvanceAndWaitReused(s);assert(events.front()==-1);}
}
int main() {
 using namespace eot::gpu;constexpr u64 MiB=1ull<<20;int cases=0;
 // All retirement routes must retain Vulkan objects until the submitted slot's fence.
 for(int route=0;route<5;++route)for(u32 slot=0;slot<2;++slot) {
  events.clear();VideoState s;s.frame=slot;auto h=host(7,route==0?65*MiB:40*MiB);
  auto* texture=h.texture.get();
  h.srv=std::make_unique<plume::RenderTextureView>(8);h.depthView=std::make_unique<plume::RenderTextureView>(9);
  h.mipViews.push_back(std::make_unique<plume::RenderTextureView>(10));
  h.mipFramebuffers.push_back(std::make_unique<plume::RenderFramebuffer>(11));
  VideoState::Framebuffer fb;fb.fb=std::make_unique<plume::RenderFramebuffer>(12);fb.attachmentCount=1;fb.attachments[0]=texture;
  s.bound_framebuffer=fb.fb.get();s.framebuffers.emplace(1,std::move(fb));
  if(route==0)ParkHostTexture(s,h); // one resource exceeds the byte limit
  else if(route==1) {ParkHostTexture(s,h);auto other=host(13,40*MiB);ParkHostTexture(s,other);assert(s.host_texture_pool_bytes==40*MiB);}
  else if(route==2) {ParkHostTexture(s,h);s.guest_frames=100;s.frame_clock[100]=3.01;EvictHostTexturePool(s);}
  else if(route==3) {ParkHostTexture(s,h);s.host_texture_pool_bytes=65*MiB;EvictHostTexturePool(s);}
  else DestroyHostTexture(s,h);
  assert(events.empty()&&s.framebuffers.empty()&&s.bound_framebuffer==nullptr);
  assert(s.texture_graveyard[slot].size()==1&&s.view_graveyard[slot].size()==3&&s.framebuffer_graveyard[slot].size()==2);
  retire(s);assert(events.size()==7&&std::find(events.begin(),events.end(),7)!=events.end());
  ++cases;
 }
 // Entry bound, empty host handling, and exact idle boundary preserve recent pool content.
 {events.clear();VideoState s;
  for(int i=0;i<65;++i){auto h=host(100+i,MiB);ParkHostTexture(s,h);}
  assert(s.host_texture_pool.size()==64&&s.host_texture_pool_bytes==64*MiB&&s.texture_graveyard[0].size()==1&&events.empty());
  retire(s);assert(events.size()==2);++cases;
 }
 {events.clear();VideoState s;auto h=host(7,MiB);ParkHostTexture(s,h);
  s.guest_frames=100;s.frame_clock[100]=3.0;EvictHostTexturePool(s);assert(s.host_texture_pool.size()==1&&events.empty());
  s.frame_clock[100]=3.001;EvictHostTexturePool(s);assert(s.host_texture_pool.empty()&&events.empty());
  retire(s);assert(events.size()==2);++cases;
 }
 std::printf("PASS: %d actual cache retirement cases; byte/count/age limits, views/framebuffers and fence-before-free order\n",cases);
}