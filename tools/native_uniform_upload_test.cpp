// Execute actual constant-file upload/cache and zero allocation code.
#include <algorithm>
#include <array>
#include <bit>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <memory>
using u32=uint32_t;using u64=uint64_t;using u8=uint8_t;
#define EOT_WARN(...) ((void)0)
namespace rex::memory {
void copy_and_swap_32_unaligned(void* d,const u32* s,u32 n){auto* bytes=static_cast<u8*>(d);const auto* src=reinterpret_cast<const u8*>(s);for(u32 i=0;i<n;++i)for(u32 k=0;k<4;++k)bytes[i*4+k]=src[i*4+3-k];}
}
namespace eot::gpu {
constexpr u32 kNumFrames=2;constexpr u64 kConstantBufferAlignment=256;
struct UploadAlloc {void*buffer=nullptr;u64 offset=0;u8*cpu=nullptr;u64 size=0,gpuVa=0;};
struct VideoState {struct Counters{u64 const_file_hits=0,const_file_clean_hits=0,const_file_mask_misses=0,constant_bytes=0;}perf;u32 slot=0;u32 recording_slot()const{return slot;}};
struct DeviceView{const u8*bytes;u32 size;const u8*Bytes(u32 offset,u32 n){return offset<=size&&n<=size-offset?bytes+offset:nullptr;}};
struct Settings{static bool FastSettersVerify(){return false;}};
static u64 epoch=1,nextOffset=0;static bool allocationFail=false;
static std::vector<std::unique_ptr<u8[]>> uploads;
u64 UploadRingEpoch(){return epoch;}
bool UploadAllocate(u64 n,u64 align,UploadAlloc*out){if(allocationFail)return false;assert(align==256);nextOffset=(nextOffset+align-1)&~(align-1);uploads.emplace_back(std::make_unique<u8[]>(n));*out={reinterpret_cast<void*>(1),nextOffset,uploads.back().get(),n,nextOffset};nextOffset+=n;return true;}
#include "actual-uniform-uploads.inc"
}
int main(){using namespace eot::gpu;unsigned cases=0;VideoState s;std::array<u8,4096> src;
for(u32 i=0;i<src.size();++i)src[i]=u8((i*31+7)%256);DeviceView view{src.data(),u32(src.size())};UploadAlloc a,b;
assert(UploadFloatFile(s,view,0,1,224,~0ull,&a));assert(a.size==3584&&a.offset%256==0);
for(u32 i=0;i<896;++i)for(u32 k=0;k<4;++k)assert(a.cpu[i*4+k]==src[i*4+3-k]);++cases;
assert(UploadFloatFile(s,view,0,1,224,0,&b)&&a.cpu==b.cpu);++cases;
assert(UploadFloatFile(s,view,0,1,224,~0ull,&b)&&a.cpu==b.cpu);++cases;
// Last active register changes, with NaN-shaped words preserved as raw bits.
const u32 words[4]{0x7fc12345,0xffc54321,0x80000000,0xffffffff};
for(unsigned i=0;i<4;++i)for(unsigned k=0;k<4;++k)src[223*16+i*4+k]=u8(words[i]>>(24-k*8));
assert(UploadFloatFile(s,view,0,1,224,1ull<<55,&b)&&a.cpu!=b.cpu&&b.size==3584);
assert(std::memcmp(b.cpu+223*16,words,16)==0);++cases;
a=b;++epoch;assert(UploadFloatFile(s,view,0,1,224,0,&b)&&a.cpu!=b.cpu);++cases;
++epoch;allocationFail=true;assert(!UploadFloatFile(s,view,0,1,224,~0ull,&a));allocationFail=false;++cases;
DeviceView truncated{src.data(),3583};assert(!UploadFloatFile(s,truncated,0,1,224,~0ull,&a));++cases;
// Vertex stage must copy all 256 registers, including the final bone/matrix word.
s.slot=0;const u32 vertexWords[4]{0x7fc12345,0xffc54321,0x80000000,0xffffffff};
for(unsigned i=0;i<4;++i)for(unsigned k=0;k<4;++k)src[255*16+i*4+k]=u8(vertexWords[i]>>(24-k*8));
assert(UploadFloatFile(s,view,0,0,256,~0ull,&a)&&a.size==4096&&a.offset%256==0);
for(u32 i=0;i<1024;++i)for(u32 k=0;k<4;++k)assert(a.cpu[i*4+k]==src[i*4+3-k]);++cases;
assert(std::memcmp(a.cpu+255*16,vertexWords,16)==0);++cases;
assert(UploadFloatFile(s,view,0,0,256,0,&b)&&a.cpu==b.cpu);++cases;
src[4095]^=1;assert(UploadFloatFile(s,view,0,0,256,1ull<<63,&b)&&a.cpu!=b.cpu);
assert(b.cpu[4092]==src[4095]);++cases;
// Expanding a cached file must allocate the complete range even with a clean dirty mask.
++epoch;assert(UploadFloatFile(s,view,0,0,16,0,&a)&&a.size==256);
assert(UploadFloatFile(s,view,0,0,256,0,&b)&&b.size==4096&&a.cpu!=b.cpu);++cases;
DeviceView shortVertex{src.data(),4095};assert(!UploadFloatFile(s,shortVertex,0,0,256,~0ull,&a));++cases;
for(unsigned slot=0;slot<kNumFrames;++slot){s.slot=slot;assert(UploadZeroBuffer(s,&a)&&a.size==4096&&a.offset%256==0);for(unsigned i=0;i<4096;++i)assert(a.cpu[i]==0);assert(UploadZeroBuffer(s,&b)&&a.cpu==b.cpu);++cases;}
std::printf("PASS: %u actual constant upload cases; full 256/224-register files, last register, raw NaN words, dirty reuse, epochs, bounds, failures and aligned zeros\n",cases);
}
