// Actual generated original-disc thunks; intercept only the final virtual dispatch.
#define NOMINMAX
#include <windows.h>
#include <rex/ppc/context.h>
#include <cstdio>
#include <cstring>
#include "guest-memory-macros.inc"
#define DEFINE_REX_FUNC(name) void name(PPCContext& ctx, uint8_t* base)
#define REX_FUNC_PROLOGUE() __builtin_assume(((size_t)base & 0x1F) == 0)
static PPCContext expected{};
static uint32_t expected_target;
static uint8_t* expected_base;
static int dispatches;
static void dispatch(uint32_t target,PPCContext& ctx,uint8_t* base) {
 if(target!=expected_target || base!=expected_base || std::memcmp(&ctx,&expected,sizeof(ctx))) {
  std::printf("FAIL virtual dispatch target=%08x expected=%08x\n",target,expected_target);std::exit(7);
 }
 ++dispatches;
 // Callee results must flow back to the original caller through the tail call.
 ctx.r3.u64=0xAABBCCDDEEFF0011ull;
 ctx.f1.f64=0.625;
}
#define REX_CALL_INDIRECT_FUNC(target) dispatch(target,ctx,base)
#include "generated-callbacks.inc"
int main() {
 auto* base=static_cast<uint8_t*>(VirtualAlloc(nullptr,0x100000000ull,MEM_RESERVE,PAGE_READWRITE));
 if(!base)return 2;
 for(uint32_t region:{0x10000u,0x88100000u,0x90100000u})
  if(!VirtualAlloc(base+region,0x10000,MEM_COMMIT,PAGE_READWRITE))return 3;
 uint32_t rng=0x73591;
 struct Thunk {void(*fn)(PPCContext&,uint8_t*);uint32_t slot;};
 const Thunk thunks[]={{sub_88133C40,52},{sub_88133C50,56},{sub_88133C60,60}};
 int cases=0;
 for(uint32_t region:{0x10000u,0x88100000u,0x90100000u}) for(const auto& thunk:thunks) for(int i=0;i<1024;++i) {
  rng=rng*1664525u+1013904223u;
  uint32_t object=region+(rng&0x7F00u),table=region+0x8000+(rng&0x7F00u);
  // Different neighbouring slots catch dispatch through the wrong callback.
  for(uint32_t slot:{52,56,60})REX_STORE_U32(table+slot,0x880A0000+((rng+slot*7)&0xFFFFu)*4);
  expected_target=REX_LOAD_U32(table+thunk.slot);REX_STORE_U32(object,table);
  uint8_t before_object[16],before_table[64];
  std::memcpy(before_object,base+object,16);std::memcpy(before_table,base+table,64);
  PPCContext ctx{};std::memset(&ctx,0xA5,sizeof(ctx));
  ctx.r1.u64=0x12348000;ctx.r3.u64=0xDEADBEEF00000000ull|object;
  ctx.lr=0x820DB828+(i%4)*4;ctx.f1.f64=double(i)*0.125;
  std::memcpy(&expected,&ctx,sizeof(ctx));expected.r11.u64=table;expected.r10.u64=expected_target;expected.ctr.u64=expected_target;
  expected_base=base;const int calls=dispatches;
  thunk.fn(ctx,base);
  expected.r3.u64=0xAABBCCDDEEFF0011ull;expected.f1.f64=0.625;
  if(dispatches!=calls+1 || std::memcmp(&ctx,&expected,sizeof(ctx)) ||
     std::memcmp(before_object,base+object,16) || std::memcmp(before_table,base+table,64))return 6;
  ++cases;
 }
 VirtualFree(base,0,MEM_RELEASE);
 std::printf("PASS: %d actual generated callback cases; BE vtables, high guest addresses, LR/arguments and callee results preserved\n",cases);
}