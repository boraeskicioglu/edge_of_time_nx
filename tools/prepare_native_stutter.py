"""Checked Switch current-frame present recovery and persistent pipeline caching."""
from pathlib import Path
import argparse,hashlib,json
from prepare_shader_uniforms import edit,write
from prepare_native_libraries import adapt_libraries,restore_libraries
from prepare_native_pixel import adapt_pipeline_pixel,restore_pipeline_pixel
from prepare_native_postprocess import adapt_pipeline_postprocess,restore_pipeline_postprocess
PINS={'present.cpp':'71cce8d75ff1eb63645cf2cac9009ecf2b01df19e6c56ee0f18b79b96c7eb348',
'plume_vulkan.cpp':'ee8b36cfcc789fc809b7d89f48c4ac01e8ed2835f14386c37f596132ad46944a'}
UPSTREAM={'pipeline_cache.cpp':'0ed2ab0c096c5e1793cf386a35fe77448e03e00a30db5679b62d28dea4ee4c6c','pso_records.cpp':'62d864c4bdd41bccf5847bb4a9c0ab2070a114b348040126bbc187a790939553'}
def adapt_present(s):
 s=edit(s,'#include "fps_overlay.h"','#include "fps_overlay.h"\n#include "present_recovery.h"')
 s=edit(s,'    front = GetGuestTextureWords(s, front_buffer_texture_va, front_fetch);',r'''    front = GetGuestTextureWords(s, front_buffer_texture_va, front_fetch);
    const bool empty = !(front_fetch[0] | front_fetch[1] | front_fetch[2] | front_fetch[3] | front_fetch[4] | front_fetch[5]);
    if (!front && empty && eot::nx::PresentRecoveryEnabled()) {
      const auto it = s.textures.find(front_buffer_texture_va);
      if (it != s.textures.end() && it->second &&
          eot::nx::RecoverablePresent(*it->second, front_buffer_texture_va, s.guest_frames)) {
        front = it->second.get();
        u32 n;
        if (DiagShouldLog(0x8012, &n))
          EOT_INFO("[nx_present] recovered empty fetch va={:#x} frame={} resolve_frame={} serial={} size={}x{}",
                   front_buffer_texture_va, s.guest_frames, front->lastResolvedFrame, front->contentSerial,
                   front->host.width, front->host.height);
      }
    }''')
 s=edit(s,'    const PerfCounters &q = s.perf_prev_frame;\n    if (p.uploads',r'''    const PerfCounters &q = s.perf_prev_frame;
    static u64 last_hitch_frame = 0;
    if (wall > 150.0 && s.guest_frames > last_hitch_frame + 30) {
      last_hitch_frame = s.guest_frames;
      EOT_INFO("[nx_hitch] frame={} wall={:.1f} pso={:.1f}/{} link={:.1f}/{} upload={:.1f}/{} fence={:.1f} acquire={:.1f} house={:.1f}",
        s.guest_frames, wall, p.pso_ms-q.pso_ms, p.psos-q.psos, p.link_ms-q.link_ms, p.links-q.links,
        p.upload_ms-q.upload_ms, p.uploads-q.uploads, p.fence_ms-q.fence_ms, p.acquire_ms-q.acquire_ms,
        p.present_house_ms-q.present_house_ms);
    }
    if (p.uploads''')
 s=edit(s,'  EOT_DEBUG("[perf] {} frames,',r'''  EOT_INFO("[nx_stutter] through={} p50={:.1f} p95={:.1f} max={:.1f} pso={:.2f}/{} link={:.2f}/{} house={:.2f} upload_max={:.2f}",
    s.guest_frames, wall_p50, wall_p95, wall_max, p.pso_ms/n, p.psos, p.link_ms/n, p.links,
    p.present_house_ms/n, p.upload_frame_max_ms);
  EOT_DEBUG("[perf] {} frames,''')
 s=edit(s,'      CaptureTextureFetch(front_buffer_texture_va, live);',r'''      CaptureTextureFetch(front_buffer_texture_va, live);
      const auto cached = s.textures.find(front_buffer_texture_va);
      if (cached != s.textures.end() && cached->second) {
        const auto& t = *cached->second;
        EOT_INFO("[nx_present] rejected recovery va={:#x} frame={} resolved={} serial={}/{} owned={} provisional={} uploaded={} mipmask={:#x} image={} depth={} clear={}",
          front_buffer_texture_va, s.guest_frames, t.lastResolvedFrame, t.resolvedOwnSerial, t.contentSerial,
          t.resolveOwned, t.resolveProvisional, t.uploaded, t.resolvedMipMask, t.host.valid(), t.host.isDepth, t.host.needsClear);
      }''')
 return s

def adapt_plume(s):
 s=edit(s,'#include "renderer_options.h"','#include "renderer_options.h"\n#include "pipeline_cache.h"')
 s=edit(s,'vkCreateGraphicsPipelines(device->vk, VK_NULL_HANDLE, 1, &pipelineInfo, nullptr, &vk);',
  'vkCreateGraphicsPipelines(device->vk, eot::nx::PipelineCacheFor(device->vk, device->physicalDeviceProperties), 1, &pipelineInfo, nullptr, &vk);\n        eot::nx::PipelineCacheBuilt(device->vk, res == VK_SUCCESS);')
 s=edit(s,'        if (vk != VK_NULL_HANDLE) {\n            vkDestroyDevice(vk, nullptr);',
  '        if (vk != VK_NULL_HANDLE) {\n            eot::nx::ShutdownPipelineCache(vk);\n            vkDestroyDevice(vk, nullptr);')
 return adapt_libraries(s)

def restore_boot_precompile(s):
 s=edit(s,'#include "boot_progress.h"\n','')
 return edit(s,'        if(!eot::nx::PrewarmContinue(rows))break;\n','')

def adapt_pipeline(s):
 s=edit(s,'#include "gpu/d3d.h"','#include "gpu/d3d.h"\n#include "pipeline_cache.h"\n#include "shader_uniforms.h"\n#include <cstdio>\n#include <filesystem>\n#include <unordered_set>')
 s=edit(s,'  bool used = false;','  bool used = false;\n  bool recorded = false;')
 s=edit(s,'if (pipeline && c.capture) {','if (pipeline && c.capture && !it->second.recorded) {')
 s=edit(s,'          CaptureLocked(s, st);','          CaptureLocked(s, st);\n          it->second.recorded = true;')
 s=edit(s,'  c.map.emplace(key, Entry{std::move(pso), source, template_index, !worker});','  c.map.emplace(key, Entry{std::move(pso), source, template_index, !worker, !worker || source == PsoSource::LocalCsv});')
 # A failed prewarm must not make later real draws permanently return null.
 s=edit(s,'    c.map.emplace(key, Entry{nullptr, source, template_index, false});','    if (!worker) c.map.emplace(key, Entry{nullptr, source, template_index, false});')
 s=edit(s,'  PipelineState st = r.state;',r'''  PipelineState st = r.state;
  st.spec &= ~eot::nx::kShaderUniformSpec;
  const ShaderCacheEntry* selected_pixel = r.state.psHash ? FindShaderCacheEntry(r.state.psHash) : nullptr;
  if (eot::nx::ShaderUniformEnabled() &&
      ((vs_entry->specConstantsMask | (selected_pixel ? selected_pixel->specConstantsMask : 0u)) & eot::nx::kShaderUniformSpec))
    st.spec |= eot::nx::kShaderUniformSpec;''')
 for old,new in [('r.state.vsHash, r.state.spec,','r.state.vsHash, st.spec,'),('r.state.psHash, r.state.spec,','r.state.psHash, st.spec,')]:s=edit(s,old,new)
 start=s.index('  PsoCaptureConfigure();',s.index('void PsoCachePrecache()'))
 stop=s.index('\n}\n\nvoid PsoCacheSetLoadingScreen',start)
 replacement=r'''  PsoCaptureConfigure();
  const auto begin = std::chrono::steady_clock::now();
  const auto path = (std::filesystem::path(PsoDir()) / eot::nx::ObservedPipelineName()).string();
  u32 built=0, existing=0, skipped=0, failed=0, rows=0;
  std::unordered_set<u64> keys;
  if (eot::nx::PipelineCacheEnabled() && eot::nx::PipelinePrewarmEnabled()) {
    std::error_code ec;
    const auto bytes=std::filesystem::file_size(path,ec);
    FILE* f=!ec && bytes<=8*1024*1024 ? std::fopen(path.c_str(),"rb") : nullptr;
    if(f) {
      char line[8192];PsoCsvLayout layout{};bool have=false;
      while(rows<4096 && std::fgets(line,sizeof(line),f)) {
        const auto length=std::strlen(line);
        if(length==sizeof(line)-1 && line[length-1]!='\n')break;
        if(!have){have=PsoCsvParseHeader(line,&layout);continue;}
        PsoRecord record{};if(!PsoRecordFromCsv(layout,line,&record))continue;
        if(!keys.insert(HashPipelineState(record.state)).second)continue;
        ++rows;
        switch(BuildPipelineFromRecord(s,record,PsoSource::LocalCsv)) {
          case PsoBuildResult::Built:++built;break;
          case PsoBuildResult::Existing:++existing;break;
          case PsoBuildResult::Skipped:++skipped;break;
          case PsoBuildResult::Failed:++failed;break;
        }
      }
      std::fclose(f);
    }
  }
  {
    std::unique_lock lock(c.mutex);
    c.capture=eot::nx::PipelineCacheEnabled();
  }
  EOT_INFO("[nx_prewarm] observed={} built={} existing={} skipped={} failed={} time={:.0f} ms; no gameplay compile workers",
    rows,built,existing,skipped,failed,
    std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count());
  return;'''
 result=adapt_pipeline_postprocess(adapt_pipeline_pixel(s[:start]+replacement+s[stop:]))
 result=edit(result,'#include <cstdio>','#include <cstdio>\n#include "boot_progress.h"')
 return edit(result,'        ++rows;','        if(!eot::nx::PrewarmContinue(rows))break;\n        ++rows;')

def adapt_records(s):
 s=edit(s,'#include "gpu/format.h"','#include "gpu/format.h"\n#include "pipeline_cache.h"')
 s=edit(s,'  c.path.clear();\n  c.headerWritten = false;',
  '  c.path = (std::filesystem::path(c.dir) / eot::nx::ObservedPipelineName()).string();\n  c.headerWritten = false;')
 start=s.index('  FILE *f = std::fopen(c.path.c_str()',s.index('void PsoCaptureFlush('))
 stop=s.index('\n  c.pending.clear();',start)+len('\n  c.pending.clear();')
 replacement='  c.written += static_cast<u32>(c.pending.size());\n  eot::nx::QueuePipelineRecords(c.path, PsoCsvHeader(), c.pending);'
 return s[:start]+replacement+s[stop:]

def prepare(root,out):
 before={};after={}
 for name,pin in PINS.items():
  s=(out/name).read_text(encoding='utf-8');digest=hashlib.sha256(s.encode()).hexdigest()
  if digest!=pin:raise ValueError('Unreviewed 0.4.11 source '+name)
  before[name]=digest;s=adapt_present(s) if name=='present.cpp' else adapt_plume(s)
  write(out/name,s);after[name]=hashlib.sha256(s.encode()).hexdigest()
 for name,pin in UPSTREAM.items():
  s=(root/'sources/EdgeOfTimeRecomp/src/gpu/pipeline'/name).read_text(encoding='utf-8');digest=hashlib.sha256(s.encode()).hexdigest()
  if digest!=pin:raise ValueError('Unreviewed upstream pipeline source '+name)
  before[name]=digest;s=adapt_pipeline(s) if name=='pipeline_cache.cpp' else adapt_records(s)
  write(out/name,s);after[name]=hashlib.sha256(s.encode()).hexdigest()
 shader=root/'out/native/shader_spirv.zst';driver=root/'out/mesa/sdk/lib/libvulkan.a'
 inputs={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [shader,driver,root/'native/pixel_specialization.cpp',root/'native/pixel_specialization.h',root/'native/postprocess_specialization.h',out/'guest_shaders.cpp',root/'native/graphics_libraries.cpp',root/'native/graphics_libraries.h',root/'native/pipeline_cache.cpp',root/'native/pipeline_cache_file.h',root/'native/cache_publish.h',root/'native/shader_uniforms.cpp',root/'out/native/shader_cache_switch.cpp',out/'device.cpp',out/'pipeline_cache.cpp',out/'pso_records.cpp']}
 key=hashlib.sha256(json.dumps({'files':inputs,'plume':after['plume_vulkan.cpp'],'format':1},sort_keys=True).encode()).hexdigest()
 legacy_path=root/'out/reports/native-boot-0.4.12/source_snapshot/out/boot-switch/native-switch/stutter-adapter.json'
 legacy=json.loads(legacy_path.read_text(encoding='utf-8'))
 excluded={'native/pipeline_cache.cpp','native/pipeline_cache_file.h','native/cache_publish.h'}
 def gpu_inputs(values):return {n.replace(chr(92),'/'):h for n,h in values.items() if n.replace(chr(92),'/') not in excluded}
 compatible=gpu_inputs(inputs)==gpu_inputs(legacy['cache_key_inputs']) and after['plume_vulkan.cpp']==legacy['output_sha256']['plume_vulkan.cpp']
 if compatible:key=legacy['cache_key']
 # Shader bytecode changes invalidate the Vulkan blob, but not an observed
 # CSV of guest hashes + canonical pipeline state. Reuse only the proven
 # same-layout journal; new UBO masks are recomputed during prewarm.
 journal_excluded=excluded|{'out/native/shader_spirv.zst','out/native/shader_cache_switch.cpp','native/shader_uniforms.cpp','native/graphics_libraries.cpp','native/graphics_libraries.h','native/pixel_specialization.cpp','native/pixel_specialization.h','native/postprocess_specialization.h','out/boot-switch/native-switch/guest_shaders.cpp'}
 def journal_inputs(values):
  result={n.replace(chr(92),'/'):h for n,h in values.items() if n.replace(chr(92),'/') not in journal_excluded}
  name='out/boot-switch/native-switch/pipeline_cache.cpp'
  if values is inputs: result[name]=hashlib.sha256(restore_boot_precompile(restore_pipeline_pixel(restore_pipeline_postprocess((out/'pipeline_cache.cpp').read_text(encoding='utf-8')))).encode()).hexdigest()
  return result
 old_uniform=root/'out/reports/native-boot-0.4.14/source_snapshot/native/shader_uniforms.cpp'
 same_binder=(root/'native/shader_uniforms.cpp').read_text(encoding='utf-8').replace('vertices=17 pixels=14','vertices=10 pixels=10')==old_uniform.read_text(encoding='utf-8')
 base_plume_hash=hashlib.sha256(restore_libraries((out/'plume_vulkan.cpp').read_text(encoding='utf-8')).encode()).hexdigest()
 journal_compatible=journal_inputs(inputs)==journal_inputs(legacy['cache_key_inputs']) and base_plume_hash==legacy['output_sha256']['plume_vulkan.cpp'] and same_binder
 journal_key=legacy['cache_key'] if journal_compatible else key
 write(out/'pipeline_cache_id.h','#pragma once\n#include <string>\nnamespace eot::nx { inline const std::string kPipelineCacheId="'+key+'"; inline const std::string kObservedPipelineId="'+journal_key+'"; }\n')
 for receipt in ['performance-adapter.json','renderer-adapter.json']:
  p=out/receipt;m=json.loads(p.read_text(encoding='utf-8'));field='output_sha256' if receipt.startswith('renderer') else 'adapted_sha256'
  m['pre_stutter_sha256']={n:d for n,d in m[field].items() if n in after}
  for name,digest in after.items():
   if name in m[field]:m[field][name]=digest
  m['stutter_adapter_composed']=True;write(p,json.dumps(m,indent=2)+'\n')
 write(out/'stutter-adapter.json',json.dumps({'input_sha256':before,'output_sha256':after,'cache_key':key,'cache_key_inputs':inputs,'legacy_0_4_12_key_reused':compatible,'observed_journal_key':journal_key,'observed_journal_layout_compatible':journal_compatible,'legacy_receipt_sha256':hashlib.sha256(legacy_path.read_bytes()).hexdigest(),
 'pre_library_plume_sha256':base_plume_hash,'graphics_libraries':'queried feature + fast linking; exact static state/spec; full pipeline fallback; max 4096 parts; destruction before device',
 'recovery':'empty-only, same VA, successful color resolve in current frame, serial and live image validation',
 'prewarm':'observed Switch CSV only, before guest launch, bounded 8 MiB/4096 keys',
 'cache_writes':'low-priority owned worker, checksummed 96 MiB bound, temp/flush/rename, join before device destroy'},indent=2)+'\n')
 print('Switch: current-frame present recovery, persistent pipeline cache and observed boot prewarm')
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',type=Path,required=True);a.add_argument('--output',type=Path,required=True);v=a.parse_args();prepare(v.root,v.output)
