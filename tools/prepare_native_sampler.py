"""Cap only anisotropic sample count; preserve original filtering/LOD/address semantics."""
from pathlib import Path
import argparse,hashlib,json
from prepare_shader_uniforms import edit,write
PIN='eab5cffb360262227610384c6f7dfc98110de498043baa22b25a8fe5cbdb5a6f'
def adapt_sampler(s):
 s=edit(s,'#include "renderer_snapshot.h"','#include "renderer_snapshot.h"\n#include "renderer_options.h"')
 return edit(s,'  const bool aniso_on = aniso > 1 && !mag_point && !min_point;',
  '  aniso = std::min(aniso, eot::nx::AnisotropyCap());\n  const bool aniso_on = aniso > 1 && !mag_point && !min_point;')
def prepare(root,out):
 p=out/'textures.cpp';s=p.read_text(encoding='utf-8');assert hashlib.sha256(s.encode()).hexdigest()==PIN
 s=adapt_sampler(s);write(p,s);digest=hashlib.sha256(s.encode()).hexdigest()
 for name in ['memory-adapter.json','performance-adapter.json']:
  p=out/name;m=json.loads(p.read_text(encoding='utf-8'));m['pre_sampler_sha256']=m['adapted_sha256']['textures.cpp'];m['adapted_sha256']['textures.cpp']=digest;m['anisotropy_cap_composed']=True;write(p,json.dumps(m,indent=2)+'\n')
 write(out/'sampler-adapter.json',json.dumps({'input_sha256':PIN,'output_sha256':digest,'default_AF_cap':4,'reference_AF_cap':16,'all_other_sampler_properties_unchanged':True},indent=2)+'\n')
 print('Switch sampler: 4x AF cap by default; 16x reference; unchanged LOD/clamps/filter modes')
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',type=Path,required=True);a.add_argument('--output',type=Path,required=True);v=a.parse_args();prepare(v.root,v.output)
