"""Explicit 512 shadow tiles and bounded main-scene shader census, after 0.4.13 adapters."""
from pathlib import Path
import argparse,hashlib,json
from prepare_shader_uniforms import edit,write
SETTINGS_PIN='2939f79849925eb1f2cc3514d81f8ddac93c15d91412016cb277a517634e1c00'
DRAW_PIN='677a3217181afcff8b27e0ae52baba7d12135b2720cf2dcc82b322dc993f5235'
def adapt_settings(s):
 s=edit(s,'#pragma once','#pragma once\n#include "shadow_scale.h"')
 start=s.index('  const i32 size = Settings::ShadowMapSize();',s.index('inline f32 ShadowMapTargetScale()'))
 stop=s.index('\n}',start)
 return s[:start]+'  return eot::nx::ShadowTargetScale(Settings::ShadowMapSize(), RenderScaleFactor());'+s[stop:]
def adapt_draw(s):
 s=edit(s,'#include "shader_uniforms.h"','#include "shader_uniforms.h"\n#include "gpu_workload.h"')
 return edit(s,'  GpuTimingCountDraw(s);','''  GpuTimingCountDraw(s);
  if (targets.width == kGuestRenderWidth && targets.height == kGuestRenderHeight &&
      targets.depth && targets.colorCount &&
      targets.colorImage[0]->format == plume::RenderFormat::R16G16B16A16_FLOAT) {
    eot::nx::NoteMainSceneDraw(vs->hash, ps ? ps->hash : 0,
        pk.indexed ? pk.index_count : pk.vertexCount, cls.additive,
        (spec & vs->entry->specConstantsMask & eot::nx::kShaderUniformSpec) != 0,
        ps && (spec & ps->entry->specConstantsMask & eot::nx::kShaderUniformSpec) != 0);
  }''')
def prepare(root,out):
 settings=(root/'sources/EdgeOfTimeRecomp/src/gpu/settings.h').read_text(encoding='utf-8')
 draw=(out/'draw.cpp').read_text(encoding='utf-8')
 assert hashlib.sha256(settings.encode()).hexdigest()==SETTINGS_PIN
 assert hashlib.sha256(draw.encode()).hexdigest()==DRAW_PIN
 settings=adapt_settings(settings);draw=adapt_draw(draw)
 write(out/'gpu/settings.h',settings);write(out/'draw.cpp',draw)
 digest=hashlib.sha256(draw.encode()).hexdigest()
 p=out/'uniform-adapter.json';m=json.loads(p.read_text(encoding='utf-8'))
 m['pre_gpu_budget_draw_sha256']=m['output_sha256']['draw.cpp'];m['output_sha256']['draw.cpp']=digest
 m['bounded_main_scene_census_composed']=True;write(p,json.dumps(m,indent=2)+'\n')
 write(out/'gpu-budget-adapter.json',json.dumps({'input_sha256':{'settings.h':SETTINGS_PIN,'draw.cpp':DRAW_PIN},'output_sha256':{'gpu/settings.h':hashlib.sha256(settings.encode()).hexdigest(),'draw.cpp':digest},'shadow_half_size_explicit_only':True,'no_extra_gpu_queries':True,'census_capacity':256,'GPU_pipeline_ABI_unchanged':True},indent=2)+'\n')
 print('GPU budget: explicit 512 shadows; bounded 256-pair main-scene census, no GPU queries')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();prepare(a.root,a.output)
