// Exercise the actual original and patched generated PPC function. Address zero
// stays uncommitted, so a missed null dereference faults this test as on Switch.
#define NOMINMAX
#include <windows.h>
#include <rex/ppc/context.h>
#include <atomic>
#include <array>
#include <cstdio>
#include <cstring>
#include <vector>
#include <cstdlib>
#include "guest-memory-macros.inc"
#define DEFINE_REX_FUNC(name) void name(PPCContext& ctx,uint8_t* base)
#define REX_FUNC_PROLOGUE() __builtin_assume(((size_t)base & 0x1F) == 0)
#define REX_CHECK_GLOBAL_LOCK() 0x8000u
#define REX_ENTER_GLOBAL_LOCK() (++atomicDepth)
#define REX_LEAVE_GLOBAL_LOCK() (--atomicDepth)
static int atomicDepth,locked,unlocked,resizeCalls,callbacks,queued,toggles,holes;
static PPCContext saved;
static constexpr uint32_t manager=0x824BE3C8,list=0x10000,stack=0x9F000;
static void __savegprlr_23(PPCContext& ctx,uint8_t*) {saved=ctx;}
static void __restgprlr_23(PPCContext& ctx,uint8_t*) {
 ctx.r23=saved.r23;ctx.r24=saved.r24;ctx.r25=saved.r25;ctx.r26=saved.r26;ctx.r27=saved.r27;
 ctx.r28=saved.r28;ctx.r29=saved.r29;ctx.r30=saved.r30;ctx.r31=saved.r31;ctx.lr=saved.r12.u64;
}
static void sub_823052D8(PPCContext& ctx,uint8_t*) {if(ctx.r3.u32!=manager+16472 || ctx.r4.s32!=-1)std::exit(20);++locked;}
static void sub_823051A8(PPCContext& ctx,uint8_t*) {if(ctx.r3.u32!=manager+16472)std::exit(21);++unlocked;}
static void sub_821063D0(PPCContext& ctx,uint8_t*) {if(ctx.r3.u32!=manager+16696 || ctx.r4.u32!=(toggles==0?1u:0u))std::exit(22);++toggles;}
static void sub_821731A0(PPCContext& ctx,uint8_t* base) {if(ctx.r3.u32!=manager+16696 || REX_LOAD_U32(ctx.r4.u32+4)!=ctx.r31.u32)std::exit(23);++queued;}
static void sub_821D78A8(PPCContext& ctx,uint8_t* base) {if(ctx.r3.u32!=manager+16392)std::exit(24);REX_STORE_U32(manager+16396,ctx.r4.u32);++resizeCalls;}
static void dispatch(uint32_t target,PPCContext& ctx,uint8_t*) {if(!ctx.r3.u32 || (target!=0x82090000 && target!=0x82090004))std::exit(25);if(target==0x82090004 && ctx.r4.u32!=1)std::exit(26);++callbacks;}
#define REX_CALL_INDIRECT_FUNC(target) dispatch(target,ctx,base)
static void EotGuestGcNullSlot(uint32_t p,uint32_t index,uint32_t remaining,uint32_t kept) {
 if(p!=list || index>=128 || !remaining || kept>index)std::exit(27);++holes;
}
#define sub_82177D80 original_gc
#include "gc_original.inc"
#undef sub_82177D80
#include "gc_patched.inc"
struct Result {std::vector<uint8_t> low,high;int lock,unlock,resize,cb,queue,toggle;};
static Result run(uint8_t* base,bool patched) {
 atomicDepth=locked=unlocked=resizeCalls=callbacks=queued=toggles=holes=0;
 PPCContext ctx{};ctx.r1.u32=stack;ctx.lr=0x82123456;
 ctx.r23.u64=0x123456789;ctx.r31.u64=0xabcdef0123;
 if(patched)sub_82177D80(ctx,base);else original_gc(ctx,base);
 if(ctx.r1.u32!=stack || ctx.lr!=0x82123456 || ctx.r23.u64!=0x123456789 || ctx.r31.u64!=0xabcdef0123 || atomicDepth)std::exit(28);
 return {{base+0x10000,base+0xA0000},{base+0x824B0000,base+0x825B0000},locked,unlocked,resizeCalls,callbacks,queued,toggles};
}
static void setup(uint8_t* base,const std::vector<int>& modes,std::vector<uint32_t>& expected,int& dead,int& queue) {
 std::memset(base+0x10000,0xA5,0x90000);std::memset(base+0x824B0000,0,0x100000);
 REX_STORE_U32(manager+16396,modes.size());REX_STORE_U32(manager+16412,list);
 REX_STORE_U32(0x824E4F4C,1000); // source timestamp (lis/addi + 0x1012c)
 REX_STORE_U32(0x824E5A98,100); // cleanup scheduling stamp; not part of object ownership
 REX_STORE_U32(0x824D0000+22200+984,100);
 expected.clear();dead=queue=0;
 for(uint32_t i=0;i<modes.size();++i) {
  const uint32_t object=0x20000+i*128;int mode=modes[i];
  REX_STORE_U32(list+i*4,mode<0?0:object);if(mode<0)continue;
  REX_STORE_U32(object,0x80000);REX_STORE_U32(0x80000,0x82090004);REX_STORE_U32(0x80008,0x82090000);
  REX_STORE_U16(object+36,mode==1?1:0);REX_STORE_U32(object+48,mode==1?1:0);
  REX_STORE_U16(object+60,10);REX_STORE_U32(object+64,mode==2?1000:0);
  REX_STORE_U32(object+72,mode==3?0x200:0);
  if(mode==0)++dead;else expected.push_back(object);
  if(mode==3)++queue;
 }
}
int main() {
 auto* base=static_cast<uint8_t*>(VirtualAlloc(nullptr,0x100000000ull,MEM_RESERVE,PAGE_READWRITE));if(!base)return 2;
 if(!VirtualAlloc(base+0x10000,0x90000,MEM_COMMIT,PAGE_READWRITE) || !VirtualAlloc(base+0x824B0000,0x100000,MEM_COMMIT,PAGE_READWRITE))return 3;
 int cases=0;std::vector<uint32_t> expected;int dead,queue;
 for(int count=0;count<=64;++count) for(int seed=0;seed<8;++seed) {
  std::vector<int> modes;for(int i=0;i<count;++i)modes.push_back((i+seed)%4);
  setup(base,modes,expected,dead,queue);const auto before=run(base,false);
  setup(base,modes,expected,dead,queue);const auto after=run(base,true);
  if(before.low!=after.low || before.high!=after.high || before.lock!=after.lock || before.unlock!=after.unlock ||
     before.resize!=after.resize || before.cb!=after.cb || before.queue!=after.queue || before.toggle!=after.toggle || holes)return 4;
  ++cases;
  if(!count)continue;
  // Front, middle, tail and all-empty arrays, plus mixed destruction/retain paths.
  for(int pattern=0;pattern<4;++pattern) {
   auto mixed=modes;for(int i=0;i<count;++i)if(pattern==3 || i==(pattern==0?0:pattern==1?count/2:count-1))mixed[i]=-1;
   setup(base,mixed,expected,dead,queue);const auto result=run(base,true);
   int empty=0;for(int m:mixed)empty+=m<0;
   if(holes!=empty || result.lock!=1 || result.unlock!=1 || result.resize!=1 || result.toggle!=2 || result.cb!=dead*2 || result.queue!=queue || REX_LOAD_U32(manager+16396)!=expected.size())return 5;
   for(uint32_t i=0;i<expected.size();++i)if(REX_LOAD_U32(list+i*4)!=expected[i])return 6;
   ++cases;
  }
 }
 VirtualFree(base,0,MEM_RELEASE);std::printf("PASS: %d actual GC cases; non-null memory/callback parity, null compaction, callbacks, locks and PPC callee-save ABI\n",cases);
}
