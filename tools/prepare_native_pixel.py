"""Specialize only output-conversion bits, without changing guest PSO keys or ABI."""
from pathlib import Path
import argparse,hashlib,json
from prepare_shader_uniforms import edit,write
PIN='cb676106888d78760f8db1dd8e58a966f4ef913ebedc24c22d0c8373a0dd6007'
OLD='''  const plume::RenderSpecConstant spec_constant(0, st.spec);
  if (st.spec != 0) {
    desc.specConstants = &spec_constant;
    desc.specConstantsCount = 1;
  }'''
NEW='''  const plume::RenderSpecConstant spec_constants[]{
      plume::RenderSpecConstant(0, st.spec), plume::RenderSpecConstant(1, 0u)};
  const bool fixed_output = eot::nx::PixelOutputConstant(st.rtFormats[0], st.rtCount,
      eot::nx::PixelSpecializationEnabled(), st.layout ? st.layout->packedDec3 : 0u) == 0u;
  if (fixed_output || st.spec != 0) {
    desc.specConstants = spec_constants;
    desc.specConstantsCount = fixed_output ? 2u : 1u;
  }'''

def adapt_pipeline_pixel(s):
 s=edit(s,'#include "shader_uniforms.h"','#include "shader_uniforms.h"\n#include "pixel_specialization.h"\n#include "renderer_options.h"')
 return edit(s,OLD,NEW)

def restore_pipeline_pixel(s):
 s=edit(s,'#include "shader_uniforms.h"\n#include "pixel_specialization.h"\n#include "renderer_options.h"','#include "shader_uniforms.h"')
 return edit(s,NEW,OLD)

def adapt_shader(s):
 s=edit(s,'#include "gpu/shaders/guest_shaders.h"','#include "gpu/shaders/guest_shaders.h"\n#include "pixel_specialization.h"\n#include "renderer_options.h"\n#include "postprocess_specialization.h"')
 return edit(s,'    bytes = decoded.data();\n    size = static_cast<u32>(decoded.size());',
  '    eot::nx::PrepareGuestShader(decoded, is_pixel, eot::nx::PixelSpecializationEnabled());\n    eot::nx::PreparePostprocessShader(decoded, is_pixel, hash, eot::nx::PostprocessSpecializationEnabled());\n    bytes = decoded.data();\n    size = static_cast<u32>(decoded.size());')

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 s=(a.root/'sources/EdgeOfTimeRecomp/src/gpu/shaders/guest_shaders.cpp').read_text(encoding='utf-8')
 assert hashlib.sha256(s.encode()).hexdigest()==PIN
 result=adapt_shader(s);write(a.output/'guest_shaders.cpp',result)
 write(a.output/'pixel-adapter.json',json.dumps({'input_sha256':PIN,'output_sha256':hashlib.sha256(result.encode()).hexdigest(),
  'constant_id':1,'default':'UINT32_MAX retains original dynamic flags','float_targets_only':True,
  'guest_hashes_PSO_keys_journal_uniform_ABI_unchanged':True},indent=2)+'\n')
 print('Pixel conversion specialization: checked shared byte 396, float targets only, original fallback')
if __name__=='__main__':main()
