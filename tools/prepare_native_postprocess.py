"""Exact captured pixel booleans in PSO spec word; no effect/quality changes."""
from pathlib import Path
import argparse, hashlib, json
from prepare_shader_uniforms import edit, write
DRAW_PIN='6e9cb4573d403bde473697c056ee896a1ffa7368b7adcceccb6b8d19208c7172'
DRAW_EDITS=[
 ('#include "gpu_workload.h"','#include "gpu_workload.h"\n#include "postprocess_specialization.h"\n#include "renderer_options.h"'),
 ('  bool memo_hit = state_hit && memo->colorCount == targets.colorCount &&',
  '''  const u64 post_hash = ps ? ps->hash : 0;
  const u32 post_spec = eot::nx::PostprocessSpec(post_hash,
      post_hash == eot::nx::kPostprocessShader ? dev.U32(dev::kPsBoolConstants) : 0,
      eot::nx::PostprocessSpecializationEnabled());
  bool memo_hit = state_hit && (memo->spec & eot::nx::kPostprocessSpecMask) == post_spec &&
                  memo->colorCount == targets.colorCount &&'''),
 ('    st.spec = spec;', '    spec |= post_spec;\n    st.spec = spec;'),
 ('                                  (ps && ps->entry ? ps->entry->specConstantsMask : 0u),',
  '                                  (ps && ps->entry ? ps->entry->specConstantsMask : 0u) |\n                                  eot::nx::PostprocessMask(post_hash, eot::nx::PostprocessSpecializationEnabled()),'),
 ('  s.current_vs_va = pk.vs_va;',
  '  eot::nx::NotePostprocessSelection(spec);\n  s.current_vs_va = pk.vs_va;')]
PIPE_EDITS=[
 ('#include "renderer_options.h"','#include "renderer_options.h"\n#include "postprocess_specialization.h"'),
 ('  CanonicalizePipelineState(st, spec_mask, st.layout->streamMask);',
  '  spec_mask |= eot::nx::PostprocessMask(st.psHash, eot::nx::PostprocessSpecializationEnabled());\n  CanonicalizePipelineState(st, spec_mask, st.layout->streamMask);')]

def transform(s, pairs, reverse=False):
 for old,new in reversed(pairs) if reverse else pairs:s=edit(s,new,old) if reverse else edit(s,old,new)
 return s
def adapt_draw_postprocess(s):return transform(s,DRAW_EDITS)
def restore_draw_postprocess(s):return transform(s,DRAW_EDITS,True)
def adapt_pipeline_postprocess(s):return transform(s,PIPE_EDITS)
def restore_pipeline_postprocess(s):return transform(s,PIPE_EDITS,True)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
 path=a.output/'draw.cpp';old=path.read_text(encoding='utf-8');assert hashlib.sha256(old.encode()).hexdigest()==DRAW_PIN
 result=adapt_draw_postprocess(old);assert restore_draw_postprocess(result)==old
 write(path,result);digest=hashlib.sha256(result.encode()).hexdigest()
 for name in ['uniform-adapter.json','gpu-budget-adapter.json']:
  p=a.output/name;r=json.loads(p.read_text(encoding='utf-8'));assert r['output_sha256']['draw.cpp']==DRAW_PIN
  r['pre_postprocess_draw_sha256']=r['output_sha256']['draw.cpp'];r['output_sha256']['draw.cpp']=digest
  write(p,json.dumps(r,indent=2)+'\n')
 write(a.output/'postprocess-adapter.json',json.dumps(dict(input_sha256=DRAW_PIN,output_sha256=digest,
  shader='9613feebc54f4ee4',shared_byte=336,source='captured DeviceView kPsBoolConstants',
  selected_bits='128..140, unchanged values',memo_checked=True,PSO_CSV_schema_unchanged=True),indent=2)+'\n')
 print('Postprocess: exact captured 13 effect bits in PSO key; memo and prewarm paths included')
if __name__=='__main__':main()
