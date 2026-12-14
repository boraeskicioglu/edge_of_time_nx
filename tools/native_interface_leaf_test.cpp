// Runs the actual newly generated leaf with SDK registers and original BE memory.
#define NOMINMAX
#include <windows.h>
#include <rex/ppc/context.h>
#include <bit>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <limits>
#include <vector>
#include "guest-memory-macros.inc"
#define DEFINE_REX_FUNC(name) void name(PPCContext& ctx, uint8_t* base)
#define REX_FUNC_PROLOGUE() __builtin_assume(((size_t)base & 0x1F) == 0)
#include "generated-leaf.inc"
int main(int argc, char** argv) {
 if(argc != 2) return 2;
 auto* base = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_READWRITE));
 if(!base || !VirtualAlloc(base+0x82000000, 0x600000, MEM_COMMIT, PAGE_READWRITE) ||
    !VirtualAlloc(base+0x10000, 0x10000, MEM_COMMIT, PAGE_READWRITE)) return 3;
 std::ifstream f(argv[1],std::ios::binary); f.read(reinterpret_cast<char*>(base+0x82000000),0x600000);
 if(!f) return 4;
 const auto minimum = std::bit_cast<float>(REX_LOAD_U32(0x82067AC0));
 const auto maximum = std::bit_cast<float>(REX_LOAD_U32(0x82067AB4));
 if(minimum != 0.0f || maximum != 1.0f) return 5;
 std::vector<uint32_t> inputs{0,0x80000000,0x3F800000,0x3F800001,0xBF800000,
  0x3E800000,0x7F800000,0xFF800000,0x7FC00000,0x7FFFFFFF,1,0x80000001};
 uint32_t rng=0x7359;
 for(int i=0;i<20000;++i) {rng = rng*1664525u+1013904223u; inputs.push_back(rng);}
 int cases=0;
 for(auto bits:inputs) for(float old : {0.0f,0.25f,1.0f}) for(uint16_t generation : {uint16_t(17),uint16_t(65535)}) {
  PPCContext ctx{}; ctx.r1.u32=0x18000; ctx.r3.u64=0xA12345678ull; ctx.lr=0x88216C9C;
  const float input = std::bit_cast<float>(bits); ctx.f1.f64=double(input);
  REX_STORE_U32(0x824C3D2C, std::bit_cast<uint32_t>(old));
  REX_STORE_U16(0x824C3D20, generation);
  sub_820AF7B8(ctx, base);
  bool update=std::isfinite(input) && input>=minimum && input<=maximum && input!=old;
  uint32_t expected=update?bits:std::bit_cast<uint32_t>(old);
  if(REX_LOAD_U32(0x824C3D2C)!=expected || REX_LOAD_U16(0x824C3D20)!=uint16_t(generation+(update?1:0)) ||
     ctx.r1.u32!=0x18000 || ctx.r3.u64!=0xA12345678ull || ctx.lr!=0x88216C9C) {
   std::printf("FAIL input=%08x old=%g generation=%u update=%d\n",bits,old,generation,update);return 6;
  }
  ++cases;
 }
 VirtualFree(base,0,MEM_RELEASE);
 std::printf("PASS: %d actual generated-leaf cases; valid/invalid/equal floats, generation wrap and ABI preserved\n",cases);
}