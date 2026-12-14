"""Checked capture/replay texture descriptors and lower-overhead Switch GPU timing.
Apply after the existing platform, memory and thread adapters. Original GPU
barriers, alias copies, draw order, resource retirement and fences stay intact.
"""
from pathlib import Path
import argparse,hashlib,json
from prepare_native_memory import edit,write
PINS={
 'render_thread.h':'54b435c736fd8446d7ec3c4fa45aefe27ce891f3f77692e429c813164132ed6d',
 'textures.cpp':'23494586660d53616d481c14f30b0b8e53a335ef6ffd0aec52c75d52b9db3f34',
 'resolve.cpp':'2f1d4e602359d775caa49871b022f01ab8c27fba6adf09f1ac33d55abe74d48a',
 'gpu_timing.cpp':'31804ea3e8174cb1c48baa2c97c70ce2b0acc9d4ca88f8d1421dd34f04be0549',
 'render_thread.cpp':'28f0ece57305f7641ebf6c5d60de672383b351907a3ae488a60c98461991e1b6'}
DISPATCH_PIN='628485431855ec605420c134bace64e7361a03267a437512d8f14d689d65989b'
ULTIMATE_DISPATCH_PIN='48b13ad583106500f5bc9238c4f6dc098bffe4cb4d1e0a5593177102ee8f6a00'
ULTIMATE_DISPATCH_PIN_P526='b61c9615c06775e2e085897c3a613122e65441e90497f89facddf3ff4e03b0c8'
ULTIMATE_DISPATCH_PIN_P757='b40671bab23141d41231043b3f1d98c3c9f977bcfc8ebde99e83008012f77492'
def texture_snapshot(s):
 old="""GuestTexture *GetGuestTexture(VideoState &s, u32 header_va, bool create_host_image) {
  if (!header_va)
    return nullptr;
  u32 fetch[6];
  if (!ReadFetch(header_va, fetch))
    return nullptr;
  auto &slot = s.textures[header_va];"""
 new="""bool CaptureTextureFetch(u32 header_va, u32 (&fetch)[6]) {
  std::memset(fetch, 0, sizeof(fetch));
  return header_va && ReadFetch(header_va, fetch);
}

GuestTexture *GetGuestTexture(VideoState &s, u32 header_va, bool create_host_image) {
  u32 fetch[6];
  if (!CaptureTextureFetch(header_va, fetch))
    return nullptr;
  return GetGuestTextureWords(s, header_va, fetch, create_host_image);
}

GuestTexture *GetGuestTextureWords(VideoState &s, u32 header_va, const u32 (&fetch)[6],
                                   bool create_host_image) {
  if (!header_va || !(fetch[0] | fetch[1] | fetch[2] | fetch[3] | fetch[4] | fetch[5]))
    return nullptr;
  auto &slot = s.textures[header_va];"""
 return edit(edit(s,'#include "gpu/textures.h"','#include "gpu/textures.h"\n#include "renderer_snapshot.h"'),old,new)

def prepare(root,out,sdk=None):
 (out/'gpu').mkdir(parents=True,exist_ok=True)
 gpu=root/'sources/EdgeOfTimeRecomp/src/gpu'
 original={}
 for name,pin in PINS.items():
  t=(gpu/name).read_text(encoding='utf-8')
  if hashlib.sha256(t.encode()).hexdigest()!=pin:raise ValueError('Unreviewed upstream '+name)
  original[name]=t
 result={}
 s=original['render_thread.h']
 s=edit(s,'#include "gpu/d3d.h"','#include "gpu/d3d.h"\n#include "renderer_snapshot.h"')
 s=edit(s,'  u32 destVa = 0;','  u32 destVa = 0;\n  u32 destFetch[6] = {};')
 s=edit(s,'  u32 va = 0;\n  plume::RenderBuffer *buffer','  u32 va = 0;\n  u32 presentFetch[6] = {};\n  plume::RenderBuffer *buffer')
 write(out/'gpu/render_thread.h',s);result['gpu/render_thread.h']=hashlib.sha256(s.encode()).hexdigest()
 s=texture_snapshot((out/'textures.cpp').read_text(encoding='utf-8'))
 write(out/'textures.cpp',s);result['textures.cpp']=hashlib.sha256(s.encode()).hexdigest()
 s=original['resolve.cpp']
 s=edit(s,'  pk.destVa = dest_texture_va;','  pk.destVa = dest_texture_va;\n  CaptureTextureFetch(dest_texture_va, pk.destFetch);')
 # Both regular resolves and movie clear-only resolves use their captured identity.
 for old in ['pk.destVa ? GetGuestTexture(s, pk.destVa, false) : nullptr',
             'dest_texture_va ? GetGuestTexture(s, dest_texture_va, false) : nullptr']:
  va='pk.destVa' if old.startswith('pk.') else 'dest_texture_va'
  s=edit(s,old,va+' ? GetGuestTextureWords(s, '+va+', pk.destFetch, false) : nullptr')
 write(out/'resolve.cpp',s);result['resolve.cpp']=hashlib.sha256(s.encode()).hexdigest()
 s=(out/'render_thread.cpp').read_text(encoding='utf-8')
 s=edit(s,'    PresentLocked(s, c.va);','    PresentCapturedLocked(s, c.va, c.presentFetch);')
 write(out/'render_thread.cpp',s);result['render_thread.cpp']=hashlib.sha256(s.encode()).hexdigest()
 s=(out/'present.cpp').read_text(encoding='utf-8')
 s=edit(s,'void PresentLocked(VideoState &s, u32 front_buffer_texture_va) {',
  'void PresentCapturedLocked(VideoState &s, u32 front_buffer_texture_va, const u32 (&front_fetch)[6]) {')
 s=edit(s,'    front = GetGuestTexture(s, front_buffer_texture_va);',
  '    front = GetGuestTextureWords(s, front_buffer_texture_va, front_fetch);')
 # Preloading may recreate a same-storage alias. Never keep a raw pointer across it.
 s=edit(s,'  GuestTexture *front = nullptr;',
  '  PreloadAnnouncedTextures(s, PsoCacheInLoadingScreen() ? 8.0 : 1.0);\n  GuestTexture *front = nullptr;')
 s=edit(s,'  }\n  PreloadAnnouncedTextures(s, PsoCacheInLoadingScreen() ? 8.0 : 1.0);\n  s.swap_chain',
  '  }\n  s.swap_chain')
 old="""    if (DiagShouldLog(0x8002, &n))
      EOT_WARN("[present] no front buffer mirror for {:#x}; presenting black",
               front_buffer_texture_va);"""
 new="""    if (DiagShouldLog(0x8002, &n)) {
      u32 live[6];
      CaptureTextureFetch(front_buffer_texture_va, live);
      EOT_WARN("[present] no front buffer mirror for {:#x}; presenting black; reason={} frame={} "
               "capture=[{:08x} {:08x} {:08x} {:08x} {:08x} {:08x}] live_diff={}",
               front_buffer_texture_va, front ? "descriptor" : "texture/image", s.guest_frames,
               front_fetch[0], front_fetch[1], front_fetch[2], front_fetch[3], front_fetch[4], front_fetch[5],
               std::memcmp(front_fetch, live, sizeof(live)) != 0);
    }"""
 s=edit(s,old,new)
 s=edit(s,'void Video::Present(u32 front_buffer_texture_va) {',"""void PresentLocked(VideoState &s, u32 front_buffer_texture_va) {
  u32 fetch[6];
  CaptureTextureFetch(front_buffer_texture_va, fetch);
  PresentCapturedLocked(s, front_buffer_texture_va, fetch);
}

void Video::Present(u32 front_buffer_texture_va) {""")
 s=edit(s,'        enqueue.cmd().va = front_buffer_texture_va;',
  '        enqueue.cmd().va = front_buffer_texture_va;\n        CaptureTextureFetch(front_buffer_texture_va, enqueue.cmd().presentFetch);')
 write(out/'present.cpp',s);result['present.cpp']=hashlib.sha256(s.encode()).hexdigest()
 s=original['gpu_timing.cpp']
 s=edit(s,'#include "gpu/settings.h"', '#include "gpu/settings.h"\n#include <rex/cvar.h>\n\nREXCVAR_DEFINE_BOOL(eot_switch_gpu_categories, false, "EdgeOfTime/Switch",\n                   "Detailed per-pass GPU timestamps (diagnostic overhead)")\n    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);')
 s=edit(s,'namespace eot::gpu {\n\nnamespace {\n\nconstexpr u32 kQueryCount', 'REXCVAR_DEFINE_BOOL(eot_switch_gpu_reset_used, true, \"EdgeOfTime/Switch\",\n                   \"Reset only the previously used timestamp query prefix\")\n    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);\n\nnamespace eot::gpu {\n\nnamespace {\n\nconstexpr u32 kQueryCount')
 s=edit(s,'  bool diag = false;','  bool diag = false;\n  bool categories = false;')
 s=edit(s,'  if (!st.pool) {\n    st.pool', '  const bool new_pool = !st.pool;\n  const u32 reset_count = (new_pool || !REXCVAR_GET(eot_switch_gpu_reset_used)) ? kQueryCount : std::max(2u, st.used);\n  if (!st.pool) {\n    st.pool')
 s=edit(s,'  st.pending = false;\n  st.used = 0;',
  '  st.categories = REXCVAR_GET(eot_switch_gpu_categories);\n  st.pending = false;\n  st.used = 0;')
 s=edit(s,'  g_open = true;','  g_open = true;\n  static bool logged = false;\n  if (!logged) {\n    logged = true;\n    EOT_INFO("[nx_gpu_timing] categories={} normal_marks={} reset_used={} NVK_timestamp_scale=1.627", st.categories, st.categories ? "per-pass" : "2", REXCVAR_GET(eot_switch_gpu_reset_used));\n  }')
 s=edit(s,'  cmd->resetQueryPool(st.pool.get(), 0, kQueryCount);',
  '  cmd->resetQueryPool(st.pool.get(), 0, reset_count);')
 s=edit(s,'  WriteMark(g_slots[g_active_slot], cmd, g_cat);',
  '  auto &st = g_slots[g_active_slot];\n  if (st.categories || GpuTimingDiagActive(s))\n    WriteMark(st, cmd, g_cat);')
 s=edit(s,'  WriteMark(st, cmd, g_cat);\n  st.pending',
  '  WriteMark(st, cmd, (st.categories || st.diag) ? g_cat : kGpuCatOther);\n  st.pending')
 s=edit(s,'  const u64 *r = st.pool->getResults();',
  '  constexpr double timestamp_ms = 1e-6;\n  const u64 *r = st.pool->getResults();')
 s=edit(s,"""  for (u64 &v : ns)
    v = static_cast<u64>(static_cast<double>(v) * period);""",
  '  // Bundled NVK/Horizon timestamps: NFSMW measured 1.627 ns per reported 1 ns.\n  // Scale deltas rather than large absolute timestamps.\n  const double timestamp_ms = period * 1.627 * 1e-6;')
 # Only Collect uses raw timestamp deltas; the CPU timing and other units are untouched.
 a=s.index('void GpuTimingCollect(');b=s.index('std::string GpuTimingSummary(',a)
 block=s[a:b].replace(' * 1e-6',' * timestamp_ms').replace('period * 1.627 * timestamp_ms','period * 1.627 * 1e-6')
 block=block.replace('constexpr double timestamp_ms = 1e-6;', 'constexpr double timestamp_ms = 1e-6;')
 block=block.replace(' * 1e-3 : 0.0',' * timestamp_ms * 1e3 : 0.0')
 s=s[:a]+block+s[b:]
 s=edit(s,'  const f64 n = static_cast<f64>(p.gpu_frames);', '''  const f64 n = static_cast<f64>(p.gpu_frames);
  if (!REXCVAR_GET(eot_switch_gpu_categories))
    return std::format("{:.2f} ms/submit; {} measured submits/{} guest frames (frame-only)",
                       p.gpu_ms / n, p.gpu_frames, p.frames) + AdapterSensorsSummary();''')
 write(out/'gpu_timing.cpp',s);result['gpu_timing.cpp']=hashlib.sha256(s.encode()).hexdigest()
 p=(sdk or root/'sources/sa2-nx/sdk')/'src/system/function_dispatcher.cpp'
 s=p.read_text(encoding='utf-8')
 dispatch_pin=hashlib.sha256(s.encode()).hexdigest()
 if dispatch_pin not in (DISPATCH_PIN,ULTIMATE_DISPATCH_PIN,ULTIMATE_DISPATCH_PIN_P526,ULTIMATE_DISPATCH_PIN_P757):raise ValueError('Unreviewed SDK dispatch')
 if dispatch_pin in (ULTIMATE_DISPATCH_PIN_P526,ULTIMATE_DISPATCH_PIN_P757):
  old="""  REX_FATAL("Call to invalid or unregistered function at guest address 0x{:08X}",
            ctx.last_indirect_target);"""
  new=r"""  std::fprintf(stderr, "[nx_guest_dispatch] target=0x%08X lr=0x%08X ctr=0x%08X "
                      "sp=0x%08X r3=0x%08X r4=0x%08X r11=0x%08X r28=0x%08X\n",
               ctx.last_indirect_target, static_cast<uint32_t>(ctx.lr), static_cast<uint32_t>(ctx.ctr.u64),
               ctx.r1.u32, ctx.r3.u32, ctx.r4.u32, ctx.r11.u32, ctx.r28.u32);
  rex::FlushLogging();
  REX_FATAL("Call to invalid or unregistered function at guest address 0x{:08X}",
            ctx.last_indirect_target);"""
 else:
  old="""static void InvalidFunctionTrap(PPCContext& ctx, uint8_t* /*base*/) {
  REX_FATAL("Call to invalid or unregistered function at guest address 0x{:08X}",
            ctx.last_indirect_target);
}"""
  new=r"""static void InvalidFunctionTrap(PPCContext& ctx, uint8_t* /*base*/) {
  // stderr is unbuffered on Horizon; retain the guest target even if async logging
  // is pre-empted by abort(). No guest-memory dereference on this error path.
  std::fprintf(stderr, "[nx_guest_dispatch] target=0x%08X lr=0x%08X ctr=0x%08X "
                      "sp=0x%08X r3=0x%08X r4=0x%08X r11=0x%08X r28=0x%08X\n",
               ctx.last_indirect_target, static_cast<uint32_t>(ctx.lr), static_cast<uint32_t>(ctx.ctr.u64),
               ctx.r1.u32, ctx.r3.u32, ctx.r4.u32, ctx.r11.u32, ctx.r28.u32);
  rex::FlushLogging();
  REX_FATAL("Call to invalid or unregistered function at guest address 0x{:08X}",
            ctx.last_indirect_target);
}"""
 s=edit(edit(s,'#include <rex/assert.h>','#include <rex/assert.h>\n#include <cstdio>'),old,new)
 write(out/'function_dispatcher.cpp',s);result['function_dispatcher.cpp']=hashlib.sha256(s.encode()).hexdigest()
 # Compose the memory receipt so it describes the final consumers, not intermediates.
 p=out/'memory-adapter.json';m=json.loads(p.read_text(encoding='utf-8'))
 m['adapted_sha256']['textures.cpp']=result['textures.cpp'];write(p,json.dumps(m,indent=2)+'\n')
 write(out/'performance-adapter.json',json.dumps({'upstream_sha256':PINS,'sdk_dispatch_sha256':dispatch_pin,
  'adapted_sha256':result,'nvk_timestamp_scale':1.627,'normal_timestamp_marks':2,
  'resource_fences_and_retirement_unchanged':True,'snapshot_bytes_per_resolve':24,'snapshot_bytes_per_present':24},indent=2)+'\n')
 print('Switch GPU: captured resolve/present descriptors; 2 normal timestamps; reset used prefix; NVK scale 1.627')
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
 ap.add_argument('--sdk',type=Path)
 a=ap.parse_args();prepare(a.root,a.output,a.sdk)
