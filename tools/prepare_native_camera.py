"""Optional secondary camera multiplier, composed after prior surface adapters."""
from pathlib import Path
import argparse,hashlib,json
from prepare_shader_uniforms import edit,write
def adapt_camera(s):
 s=edit(s,'#include "gpu/surfaces.h"','#include "gpu/surfaces.h"\n#include "renderer_options.h"')
 return edit(s,'  return std::max(1.0f, wide ? base : base * pip);',
  '  return std::max(1.0f, wide ? base : base * pip) * eot::nx::SecondaryCameraScale();')
def restore_camera(s):
 s=edit(s,'#include "gpu/surfaces.h"\n#include "renderer_options.h"','#include "gpu/surfaces.h"')
 return edit(s,'  return std::max(1.0f, wide ? base : base * pip) * eot::nx::SecondaryCameraScale();',
  '  return std::max(1.0f, wide ? base : base * pip);')
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 previous=a.root/'out/reports/native-boot-0.4.16/source_snapshot/out/boot-switch/native-switch/surfaces.cpp'
 before=(a.output/'surfaces.cpp').read_text(encoding='utf-8');assert before==previous.read_text(encoding='utf-8')
 after=adapt_camera(before);write(a.output/'surfaces.cpp',after)
 write(a.output/'camera-adapter.json',json.dumps({'previous_0_4_16_sha256':hashlib.sha256(previous.read_bytes()).hexdigest(),
  'output_sha256':hashlib.sha256(after.encode()).hexdigest(),'main_scene_shadow_postprocess_scaling_unchanged':True,
  'change':'one multiplier in TextureCameraScale only; default 1.0'},indent=2)+'\n')
 print('Optional secondary camera scale: default 1, main/shadow/standard postprocess branches preserved')
if __name__=='__main__':main()
