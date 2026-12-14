"""Restore disc Swap shadow bookkeeping and suppress its exact event-timeout resubmit."""
from pathlib import Path
import argparse,hashlib,json
from prepare_shader_uniforms import edit,write
PIN='373ad7d1ae6abe7545a9cea8aff9a1152a1ec0122813cd2e68e46fb08c5ae0cd'
def prepare(root,out):
 p=root/'sources/EdgeOfTimeRecomp/src/gpu/hooks/state.cpp';s=p.read_text(encoding='utf-8');digest=hashlib.sha256(s.encode()).hexdigest()
 if digest!=PIN:raise ValueError('Unreviewed disc state hook source')
 s=edit(s,'#include "gpu/trace.h"','#include "gpu/trace.h"\n#include "swap_shadow.h"')
 s=edit(s,'  const u32 front = ctx.r4.u32;\n  EOT_TRACE_CALL("Swap front={:#x}", front);\n  Video::Present(front);',
  '  const u32 device = ctx.r3.u32, front = ctx.r4.u32;\n  EOT_TRACE_CALL("Swap front={:#x}", front);\n  if (eot::nx::PrepareNativeSwap(base, device, front, static_cast<u32>(ctx.lr)))\n    Video::Present(front);')
 write(out/'state.cpp',s)
 write(out/'swap-adapter.json',json.dumps({'upstream_sha256':digest,'output_sha256':hashlib.sha256(s.encode()).hexdigest(),
 'disc_swap':'822352A0','shadow_offset':15232,'shadow_bytes':52,'counter_offset':16952,
 'timeout_caller':'8223CA50','timeout_return':'8223CB58','filter':'exact caller LR AND front == device+15232; no generic empty-fetch suppression'},indent=2)+'\n')
 print('Switch Swap: restored BE count + 52-byte cached front; exact timeout resubmits bypass native present')
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',type=Path,required=True);a.add_argument('--output',type=Path,required=True);v=a.parse_args();prepare(v.root,v.output)
