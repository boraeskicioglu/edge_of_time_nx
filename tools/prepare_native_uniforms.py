"""Compose the vertex/pixel UBO integration after the existing Horizon adapters."""
from pathlib import Path
import argparse,hashlib,json
from prepare_shader_uniforms import edit,write
PINS={'draw.cpp':'811c7cff3d4868ae1462dec69a85f6ba7bd34a418dda68ef81d8f2624e9960d2',
      'device.cpp':'249525e1537b24673224f939df80b9828a51d2ea340453ab4dde4e74c626017d',
      'frame_ring.cpp':'a3a0f8bb38c4705ee19380748347fea998c6946e0d213a3cfecb92d8acaedc27'}
def adapt_ring(s):
    s=edit(s,'#include "gpu/render_thread.h"','#include "gpu/render_thread.h"\n#include "shader_uniforms.h"')
    s=edit(s,'  s.command_list->begin();','  s.command_list->begin();\n  eot::nx::ShaderUniformBeginCommandList();')
    return edit(s,'  UploadRingResetFrame(slot);','  eot::nx::ShaderUniformResetFrame(slot);\n  UploadRingResetFrame(slot);')
def prepare(root,out):
    inputs={};outputs={}
    for name,pin in PINS.items():
        p=root/'sources/EdgeOfTimeRecomp/src/gpu/draw.cpp' if name=='draw.cpp' else out/name
        s=p.read_text(encoding='utf-8');h=hashlib.sha256(s.encode()).hexdigest()
        if h!=pin:raise ValueError('Changed pre-uniform source '+name)
        inputs[name]=h
        if name=='draw.cpp':
            s=edit(s,'#include "gpu/draw.h"','#include "gpu/draw.h"\n#include "shader_uniforms.h"')
            s=edit(s,'if (!UploadAllocate(4096, 16, out))','if (!UploadAllocate(4096, kConstantBufferAlignment, out))')
            s=edit(s,'  pk.velocity = false;','  const bool uniform_constants = (vs->entry->specConstantsMask & eot::nx::kShaderUniformSpec) ||\n      (ps && (ps->entry->specConstantsMask & eot::nx::kShaderUniformSpec));\n  pk.velocity = false;')
            s=edit(s,'const u32 regs = std::clamp(vs->floatConstantRegs, 16u, 256u);','const u32 regs = uniform_constants ? 256u : std::clamp(vs->floatConstantRegs, 16u, 256u);')
            s=edit(s,'0, vs->floatConstantRegs,','0, uniform_constants ? 256u : vs->floatConstantRegs,')
            s=edit(s,'ps ? ps->floatConstantRegs : 16u','uniform_constants ? 224u : (ps ? ps->floatConstantRegs : 16u)')
            s=edit(s,'    spec |= layout->spec;','    spec |= layout->spec;\n    if (eot::nx::ShaderUniformEnabled()) spec |= eot::nx::kShaderUniformSpec;')
            s=edit(s,'  const UploadAlloc *roots[2] = {&pk.vs_consts, &pk.ps_consts};',"""  if (((vs->entry->specConstantsMask & eot::nx::kShaderUniformSpec) ||
       (ps && (ps->entry->specConstantsMask & eot::nx::kShaderUniformSpec))) &&
      !eot::nx::ShaderUniformBind(s, pk.vs_consts, pk.ps_consts, shared_alloc)) {
    s.perf.draws_skipped++;
    return;
  }
  const UploadAlloc *roots[2] = {&pk.vs_consts, &pk.ps_consts};""")
        elif name=='frame_ring.cpp':s=adapt_ring(s)
        else:
            s=edit(s,'#include <switch.h>','#include <switch.h>\n#include "shader_uniforms.h"')
            s=edit(s,'    EOT_ERROR("createPipelineLayout failed");\n    return false;\n  }','    EOT_ERROR("createPipelineLayout failed");\n    return false;\n  }\n  if (!eot::nx::ShaderUniformInit(s)) return false;')
            s=edit(s,'  s.swap_framebuffers.clear();\n  s.render_semaphores.clear();\n  s.swap_chain.reset();','  eot::nx::ShaderUniformShutdown();\n  s.swap_framebuffers.clear();\n  s.render_semaphores.clear();\n  s.swap_chain.reset();')
        write(out/name,s);outputs[name]=hashlib.sha256(s.encode()).hexdigest()
    memory=json.loads((out/'memory-adapter.json').read_text(encoding='utf-8'))
    for name in ('device.cpp','frame_ring.cpp'):memory['adapted_sha256'][name]=outputs[name]
    memory['uniform_descriptor_lifecycle_added']=True
    write(out/'memory-adapter.json',json.dumps(memory,indent=2)+'\n')
    write(out/'uniform-adapter.json',json.dumps({'input_sha256':inputs,'output_sha256':outputs,
        'descriptor_reset_after_fence_before_upload_reset':True,'vertex_bytes':4096,'pixel_bytes':3584,'shared_bytes':944,
        'unselected_shaders_BDA_unchanged':True},indent=2)+'\n')
    print('Switch vertex/pixel UBO integration: immutable descriptor triples; reset after frame fence')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();prepare(a.root,a.output)
