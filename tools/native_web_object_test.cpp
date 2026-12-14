// Execute the original generated callbacks with SDK PPC registers and BE memory.
#define NOMINMAX
#include <windows.h>
#include <rex/ppc/context.h>
#include <cstdio>
#include <cstring>
#include <array>
#include <utility>
#include "guest-memory-macros.inc"
#define DEFINE_REX_FUNC(name) void name(PPCContext& ctx,uint8_t* base)
#define REX_FUNC_PROLOGUE() __builtin_assume(((size_t)base & 0x1F) == 0)
static PPCContext saved;
// Only the standard prologue/epilogue helpers are intercepted in the constructor test.
static void __savegprlr_14(PPCContext& ctx,uint8_t*) {saved=ctx;}
static void __restgprlr_14(PPCContext& ctx,uint8_t*) {
 ctx.r14=saved.r14;
 ctx.r15=saved.r15;
 ctx.r16=saved.r16;
 ctx.r17=saved.r17;
 ctx.r18=saved.r18;
 ctx.r19=saved.r19;
 ctx.r20=saved.r20;
 ctx.r21=saved.r21;
 ctx.r22=saved.r22;
 ctx.r23=saved.r23;
 ctx.r24=saved.r24;
 ctx.r25=saved.r25;
 ctx.r26=saved.r26;
 ctx.r27=saved.r27;
 ctx.r28=saved.r28;
 ctx.r29=saved.r29;
 ctx.r30=saved.r30;
 ctx.r31=saved.r31;
 ctx.lr=saved.r12.u64;
}
static uint32_t expectedTarget,expectedObject;
static uint64_t expectedR4,expectedR5,expectedLR;
static int dispatches;
static void dispatch(uint32_t target,PPCContext& ctx,uint8_t*) {
 if(target!=expectedTarget || ctx.r3.u32!=expectedObject+156 || ctx.r4.u64!=expectedR4 ||
    ctx.r5.u64!=expectedR5 || ctx.lr!=expectedLR || ctx.ctr.u32!=target)std::exit(9);
 ++dispatches;ctx.r3.u64=0x1234567887654321ull;
}
#define REX_CALL_INDIRECT_FUNC(target) dispatch(target,ctx,base)
#include "generated-object-functions.inc"
#include "expected-object-interface.inc"
int main() {
 auto* base=static_cast<uint8_t*>(VirtualAlloc(nullptr,0x100000000ull,MEM_RESERVE,PAGE_READWRITE));
 if(!base)return 2;
 for(uint32_t region:{0x10000u,0x88000000u,0x824b0000u,0x82550000u})
  if(!VirtualAlloc(base+region,0x10000,MEM_COMMIT,PAGE_READWRITE))return 3;
 int cases=0;uint32_t rng=0xDB1979E8u;
 for(uint32_t region:{0x10000u,0x88000000u}) {
  for(uint32_t slot=0;slot<32;++slot) for(uint32_t iteration=0;iteration<64;++iteration) {
   const uint32_t object=region+0x1000,records=region+0x2000,dest=region+0x8000,table=region+0x4000;
   rng=rng*1664525u+1013904223u;
   const uint32_t serial=iteration==0?7u:(rng&0xffffu),index=iteration%8;
   for(int j=0;j<48;++j)REX_STORE_U32(records+index*92+j*4,rng+j*0x19FA8201u);
   REX_STORE_U32(object+328,records);REX_STORE_U32(object+156,table);
   REX_STORE_U32(table+52,0x820A0000u+(rng&0xfffcu));
   for(int mode=0;mode<5;++mode) {
    REX_STORE_U32(0x82551298+20+slot*8,serial);REX_STORE_U32(0x82551298+24+slot*8,mode==4?0u:object);
    const uint32_t handle=mode==1?0xffffffffu:mode==2?0x00200007u:(slot<<16)|(mode==3?(serial^1):serial);
    std::memset(base+dest-16,0xC3,80);PPCContext ctx{};
    ctx.r1.u64=region+0xf000;ctx.lr=0x88168D50;ctx.r3.u64=handle;ctx.r4.u64=index;ctx.r5.u64=dest;
    ctx.r14.u64=0xAEBFF00123ull;
    sub_820D79E8(ctx,base);
    const uint32_t offsets[]={0,4,8,12,16,20,36,40,44};
    for(int j=0;j<9;++j)if(REX_LOAD_U32(dest+j*4)!=(mode==0?REX_LOAD_U32(records+index*92+offsets[j]):0xC3C3C3C3u))return 4;
    for(int j=-16;j<64;++j)if((j<0 || j>=36) && base[dest+j]!=0xC3)return 5;
    if(ctx.r1.u64!=region+0xf000 || ctx.lr!=0x88168D50 || ctx.r5.u64!=dest || ctx.r14.u64!=0xAEBFF00123ull)return 6;
    ++cases;
    ctx={};ctx.r1.u64=region+0xf000;ctx.lr=0x88168D50;ctx.r3.u64=handle;ctx.r4.u64=0x1111222233334444ull;ctx.r5.u64=dest;
    expectedTarget=REX_LOAD_U32(table+52);expectedObject=object;expectedR4=ctx.r4.u64;expectedR5=dest;expectedLR=ctx.lr;
    const int before=dispatches;sub_820D83B0(ctx,base);
    if(dispatches!=before+(mode==0) || ctx.r3.u64!=(mode==0?0x1234567887654321ull:0ull) || ctx.lr!=expectedLR)return 7;
    ++cases;
   }
  }
 }
 // The reported interface lives at object+4 = 824BC038.
 PPCContext ctx{};ctx.r3.u32=0x824BC034;ctx.r1.u32=0x18000;ctx.lr=0x88168D50;
 std::memset(base+0x824BC034,0xCA,128);sub_820D8440(ctx,base);
 for(auto [offset,target]:objectEntries) {if(REX_LOAD_U32(0x824BC034+offset)!=target)return 8;++cases;}
 if(REX_LOAD_U32(0x824BC034)!=0xCACACACAu || REX_LOAD_U32(0x824BC034+116)!=0xCACACACAu || ctx.lr!=0x88168D50)return 10;
 VirtualFree(base,0,MEM_RELEASE);
 std::printf("PASS: %d actual generated object cases; transform words/stride, invalid handles, virtual tail-call ABI, reported handle 7 and complete constructor\n",cases);
}
