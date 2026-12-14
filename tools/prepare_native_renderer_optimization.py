"""Checked layout-specific image barriers, compact descriptor table and native FPS HUD."""
from pathlib import Path
import argparse,hashlib,json
from prepare_shader_uniforms import edit,write
PINS={'device.cpp':'15b43698e36ab7ce1186d072ae46d85cb95fdaf29a6332ec80d5cdf7c5664f2d',
 'frame_ring.cpp':'6dd542ed671083a2d7281101d111508f9c24e04821cd0daef8c15517e176034f',
 'plume_vulkan.cpp':'0c9e60ba084fc47ab885a8ecfa3aecd6f74a37f1cadf92d54c76cd6cc1cd6697',
 'present.cpp':'2417178eef357d0335fb1c08296243ffe71f339c247c0e2328caa77585b59898'}
def adapt_ring(s):
 s=edit(s,'#include "shader_uniforms.h"','#include "shader_uniforms.h"\n#include "renderer_options.h"')
 s=edit(s,'      s.descriptor_slot_used[i] = true;','      s.descriptor_slot_used[i] = true;\n      eot::nx::NoteTextureDescriptor(static_cast<u32>(i));')
 return edit(s,'"bindless texture heap full at {} slots", kBindlessTextureCount','"bindless texture heap full at {} slots", s.descriptor_slot_used.size()',count=2)
def prepare(root,out):
 result={};original={}
 for name,pin in PINS.items():
  s=(out/name).read_text(encoding='utf-8');digest=hashlib.sha256(s.encode()).hexdigest()
  if digest!=pin:raise ValueError('Unreviewed pre-renderer source '+name)
  original[name]=digest
  if name=='frame_ring.cpp':s=adapt_ring(s)
  elif name=='device.cpp':
   s=edit(s,'#include "shader_uniforms.h"','#include "shader_uniforms.h"\n#include "renderer_options.h"')
   s=edit(s,'kBindlessTextureCount','eot::nx::TextureDescriptorCount()',count=4)
  elif name=='present.cpp':
   s=edit(s,'#include <plume_render_interface.h>','#include <plume_render_interface.h>\n#include "fps_overlay.h"')
   s=edit(s,'    RunOverlayDrawHook(cmd, s.swap_framebuffers[image].get(), out_w, out_h);',
     '    RunOverlayDrawHook(cmd, s.swap_framebuffers[image].get(), out_w, out_h);\n    eot::nx::DrawFpsOverlay(cmd, out_w, out_h, PerfNow(), PerfMsPerTick());')
   s=edit(s,'    if (!presented) {','    eot::nx::FpsPresented(PerfNow(), PerfMsPerTick(), presented);\n    if (!presented) {')
  else:
   s=edit(s,'#include "zcull_policy.h"','#include "zcull_policy.h"\n#include "renderer_barrier_policy.h"\n#include "renderer_options.h"')
   s=edit(s,'            imageMemoryBarrier.srcAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT; // TODO\n            imageMemoryBarrier.dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT; // TODO',
    '            const auto access = eot::nx::ImageBarrierAccess(interfaceTexture->textureLayout, textureBarrier.layout,\n                interfaceTexture->barrierStages, stages, eot::nx::PreciseImageBarriersEnabled());\n            imageMemoryBarrier.srcAccessMask = access.source;\n            imageMemoryBarrier.dstAccessMask = access.destination;\n            eot::nx::NoteImageBarrier(access.precise);')
  write(out/name,s);result[name]=hashlib.sha256(s.encode()).hexdigest()
 for receipt in ['memory-adapter.json','uniform-adapter.json','performance-adapter.json']:
  p=out/receipt;m=json.loads(p.read_text(encoding='utf-8'));field='output_sha256' if receipt.startswith('uniform') else 'adapted_sha256'
  for name,digest in result.items():
   if name in m[field]:m[field][name]=digest
  m['renderer_optimization_composed']=True;write(p,json.dumps(m,indent=2)+'\n')
 write(out/'renderer-adapter.json',json.dumps({'input_sha256':original,'output_sha256':result,
  'image_access_masks_only':True,'buffer_access_and_all_stage_masks_unchanged':True,'source_and_destination_stage_guards':True,
  'texture_capacity':{'compact':16384,'reference':32768},'FPS':'successful present intervals; 500 ms sample; reset after 2 s gap'},indent=2)+'\n')
 print('Switch renderer: guarded image accesses, compact texture table and native presented-frame FPS HUD')
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
 a=ap.parse_args();prepare(a.root,a.output)
