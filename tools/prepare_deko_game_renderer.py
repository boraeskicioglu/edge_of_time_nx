"""Reviewed native EOT frontend -> separate deko3d compilation units.

Consumes the existing checked Horizon adapters. Does not write to the upstream
checkout, Vulkan generated sources, shader cache or delivered NROs.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
from prepare_deko_backend import ROOT, replace

SNAP = ROOT / 'out/reports/native-boot-0.4.20/source_snapshot'
UAM_EXE = ROOT / 'out/deko-tools-p757/uam/uam.exe'


def between(text, start, end, new):
    a = text.index(start)
    b = text.index(end, a)
    return text[:a] + new + text[b:]


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding='utf-8') != text:
        path.write_text(text, encoding='utf-8', newline='\n')


def adapt_device(text):
    text = text.replace('<plume_vulkan.h>', '<plume_deko3d.h>')
    text = text.replace('CreateVulkanInterface', 'CreateDeko3DInterface').replace('return "Vulkan";', 'return "deko3d";')
    text = replace(text, 'static_cast<plume::VulkanBuffer *>(buffer.get())->vk == VK_NULL_HANDLE',
                   'static_cast<plume::Deko3DBuffer *>(buffer.get())->gpu == 0')
    text = replace(text, 'static_cast<plume::VulkanTexture *>(texture.get())->vk == VK_NULL_HANDLE',
                   '!static_cast<plume::Deko3DTexture *>(texture.get())->valid')
    text = replace(text, 'static_cast<plume::VulkanGraphicsPipeline *>(pipeline.get())->vk == VK_NULL_HANDLE',
                   '!static_cast<plume::Deko3DGraphicsPipeline *>(pipeline.get())->valid')
    a = text.index('    VkBufferImageCopy region{};')
    b = text.index('\n  }\n#endif', a)
    text = text[:a] + '''    const auto dst=plume::RenderTextureCopyLocation::PlacedFootprint(readback.get(),
        plume::RenderFormat::R8G8B8A8_UNORM,w,h,1,row);
    const auto src=plume::RenderTextureCopyLocation::Subresource(target.texture.get());
    cmd->copyTextureRegion(dst,src,0,0,0,nullptr);''' + text[b:]
    text = replace(text, '  s.render_iface = plume::CreateDeko3DInterface();',
                   '  eot::nx::deko::ConfigureBackend();\n  s.render_iface = plume::CreateDeko3DInterface();')
    text = '#include "game_support.h"\n' + text
    text = replace(text, '#include "shaders/blit_ps.hlsl.spirv.h"',
                   '#include "shaders/blit_ps.hlsl.spirv.h"\n#include "shaders/present_default.h"\n'
                   '#ifdef EOT_DEKO_ULTIMATE\n#include "shaders/resolve_copy.h"\n#endif')
    signature = 'plume::RenderPipeline *GetBlitPipeline(VideoState &s, plume::RenderFormat rt_format, u32 samples)'
    start = text.index(signature)
    end = text.index('plume::RenderPipeline *GetDepthCopyPipeline', start)
    blit = text[start:end]
    blit = replace(blit, signature, '''enum class BlitShader : u64 { General, Present, ResolveCopy };

static plume::RenderPipeline *BlitPipeline(VideoState &s, plume::RenderFormat rt_format,
                                           u32 samples, BlitShader use)''')
    blit = replace(blit, '(static_cast<u64>(samples) << 32);', '(static_cast<u64>(samples) << 32) | (u64(use) << 62);')
    blit = replace(blit, '  desc.pixelShader = s.blit_ps.get();', '''  // Plume copies shader usage at PSO creation. Compiled programs live on the device.
  std::unique_ptr<plume::RenderShader> shader;
  if (use == BlitShader::Present)
    shader = s.device->createShader(EOT_SHADER_BLOB(present_default), "main", kHostShaderFormat);
#ifdef EOT_DEKO_ULTIMATE
  if (use == BlitShader::ResolveCopy)
    shader = s.device->createShader(EOT_SHADER_BLOB(resolve_copy), "main", kHostShaderFormat);
#endif
  if (use != BlitShader::General) {
    if (!shader) {
      s.blit_pipelines.emplace(key, nullptr);
      return nullptr;
    }
  }
  desc.pixelShader = shader ? shader.get() : s.blit_ps.get();''')
    blit = replace(blit, '  if (!pso)\n    return nullptr;', '''  if (!pso) {
    if (use != BlitShader::General) s.blit_pipelines.emplace(key, nullptr);
    return nullptr;
  }''')
    text = text[:start] + blit + signature + ''' {
  return BlitPipeline(s, rt_format, samples, BlitShader::General);
}

plume::RenderPipeline *GetDefaultPresentPipeline(VideoState &s) {
  return BlitPipeline(s, plume::RenderFormat::B8G8R8A8_UNORM, 1, BlitShader::Present);
}

#ifdef EOT_DEKO_ULTIMATE
plume::RenderPipeline *GetResolveCopyPipeline(VideoState &s, plume::RenderFormat format) {
  return BlitPipeline(s, format, 1, BlitShader::ResolveCopy);
}
#endif

''' + text[end:]
    text = replace(text, '          plume::RenderFormat::R16G16B16A16_UNORM, DepthRenderTargetFormat()};',
                   '          plume::RenderFormat::R16G16B16A16_UNORM, plume::RenderFormat::R10G10B10A2_UNORM, DepthRenderTargetFormat()};')
    return text


def adapt_format(text):
    text = '#include "game_support.h"\n' + text
    text = replace(text, '''  case xe::ColorRenderTargetFormat::k_2_10_10_10:
  case xe::ColorRenderTargetFormat::k_2_10_10_10_AS_10_10_10_10:
    return F::R16G16B16A16_UNORM;''', '''  case xe::ColorRenderTargetFormat::k_2_10_10_10:
#ifdef EOT_DEKO_ULTIMATE
    return eot::nx::deko::Format10BitEnabled() ? F::R10G10B10A2_UNORM : F::R16G16B16A16_UNORM;
#endif
  case xe::ColorRenderTargetFormat::k_2_10_10_10_AS_10_10_10_10:
    return F::R16G16B16A16_UNORM;''')
    text = replace(text, '''  case xe::TextureFormat::k_8_8_8_8_GAMMA_EDRAM:
    m.format = F::R8G8B8A8_UNORM;
    break;''', '''  case xe::TextureFormat::k_8_8_8_8_GAMMA_EDRAM:
    m.format = F::R8G8B8A8_UNORM;
#ifdef EOT_DEKO_ULTIMATE
    if (eot::nx::deko::Srgb8TextureEnabled()) m.srgbFormat = F::R8G8B8A8_UNORM_SRGB;
#endif
    break;''')
    text = replace(text, '''  case xe::TextureFormat::k_2_10_10_10:
  case xe::TextureFormat::k_2_10_10_10_AS_16_16_16_16:
    return F::R16G16B16A16_UNORM;''', '''  case xe::TextureFormat::k_2_10_10_10:
#ifdef EOT_DEKO_ULTIMATE
    return eot::nx::deko::Format10BitEnabled() ? F::R10G10B10A2_UNORM : F::R16G16B16A16_UNORM;
#endif
  case xe::TextureFormat::k_2_10_10_10_AS_16_16_16_16:
    return F::R16G16B16A16_UNORM;''')
    return text


def adapt_resolve(text):
    text = replace(text, '#include "gpu/taa.h"', '#include "gpu/taa.h"\n#include "game_support.h"')
    text = replace(text, 'i32 Signed6(u32 v) {', '''#ifdef EOT_DEKO_ULTIMATE
// Renut's draw-resolve technique. The caller already checked the copy rectangle
// and scale. Limit the shader round trip to identity 8-bit UNORM formats.
bool DrawResolveCopy(VideoState &s, HostTexture &source, GuestTexture &target,
                     const plume::RenderRect &rect, i32 source_x, i32 source_y) {
  using Format = plume::RenderFormat;
  auto &dest = target.host;
  if ((source.format != Format::R8G8B8A8_UNORM && source.format != Format::B8G8R8A8_UNORM) ||
      source.texture == dest.texture || source.needsClear || !dest.renderable ||
      source.viewDimension != plume::RenderTextureViewDimension::TEXTURE_2D ||
      dest.viewDimension != plume::RenderTextureViewDimension::TEXTURE_2D ||
      source.arraySize != 1 || dest.arraySize != 1 || source.depth != 1 || dest.depth != 1 ||
      dest.mipLevels != 1 || dest.sampleCount != 1)
    return false;

  auto *pipeline = GetResolveCopyPipeline(s, dest.format);
  if (!pipeline)
    return false;
  auto *framebuffer = GetMipFramebuffer(s, target, 0);
  if (!framebuffer)
    return false;
  const u32 descriptor = BindTextureSRVLocked(s, source);
  if (descriptor == kInvalidDescriptorIndex)
    return false;

  const HostTextureTransition transitions[] = {
      {&source, plume::RenderTextureLayout::SHADER_READ},
      {&dest, plume::RenderTextureLayout::COLOR_WRITE}};
  TransitionManyLocked(s, transitions, 2);
  auto *cmd = s.command_list;
  if (s.bound_framebuffer != framebuffer) {
    cmd->setFramebuffer(framebuffer);
    s.bound_framebuffer = framebuffer;
  }
  s.bound_draw_targets_valid = false;
  if (s.bound_pipeline != pipeline) {
    cmd->setPipeline(pipeline);
    s.bound_pipeline = pipeline;
  }
  const plume::RenderViewport vp(float(rect.left), float(rect.top), float(rect.right - rect.left),
                                 float(rect.bottom - rect.top), 0.0f, 1.0f);
  cmd->setViewports(&vp, 1);
  cmd->setScissors(&rect, 1);
  static_assert(kCopyPushConstantByteOffset == 24);
  static_assert(offsetof(CopyPushConstants, resourceDescriptorIndex) == 0);
  static_assert(offsetof(CopyPushConstants, rect) == 16);
  static_assert(kSamplerPointClamp == 1);
  CopyPushConstants pc;
  pc.resourceDescriptorIndex = descriptor;
  pc.rect[0] = float(source_x - rect.left);
  pc.rect[1] = float(source_y - rect.top);
  cmd->setGraphicsPushConstants(kCopyPushConstantRangeIndex, &pc, kCopyPushConstantByteOffset, sizeof(pc));
  if (GpuTimingDiagActive(s))
    GpuTimingDiagMark(s, cmd, "resolve draw-copy");
  cmd->drawInstanced(3, 1, 0, 0);
  eot::nx::deko::NoteDrawResolve();
  return true;
}
#endif

i32 Signed6(u32 v) {''')
    return replace(text, '''        auto *cmd = s.command_list;
        const HostTextureTransition transitions[] = {
            {src_host, plume::RenderTextureLayout::COPY_SOURCE},''', '''#ifdef EOT_DEKO_ULTIMATE
        if (!depth_source && level == 0 && eot::nx::deko::DrawResolvesEnabled() &&
            DrawResolveCopy(s, *src_host, target, plume::RenderRect(hx0, hy0, hx1, hy1), sx0h, sy0h)) {
          resolve_dynamic_valid = false;
          mark(target, level);
          return true;
        }
#endif
        auto *cmd = s.command_list;
        const HostTextureTransition transitions[] = {
            {src_host, plume::RenderTextureLayout::COPY_SOURCE},''')


def adapt_guest(text):
    text = '#include "shader_archive.h"\n#include "zstd_dksh_cache.h"\n#include "game_support.h"\n#include "texture_masks.h"\n#include <plume_deko3d.h>\n#include <rex/filesystem.h>\n' + text
    text = replace(text, '  std::vector<u8> blob;',
                   '  std::vector<u8> blob;\n  std::shared_ptr<eot::nx::deko::ShaderArchive> archive, formats, textures, queries, spec_v4;\n  std::shared_ptr<eot::nx::deko::ZstdDkshCache> zstd_cache;')
    text = between(text, 'std::string GuestEntryPoint(', '\n#if defined(EOT_MVK)',
                   'std::string GuestEntryPoint(const u8*,size_t) { return "main"; }\n')
    text = between(text, 'bool GuestShadersInit() {', '\nu32 GuestShaderCacheCount()', '''bool GuestShadersInit() {
  auto &c=cache();
  if(c.ready) return bool(c.archive);
  auto archive=std::make_shared<eot::nx::deko::ShaderArchive>();
  std::string error;
  const auto exeDir=rex::filesystem::GetExecutableFolder();
  const auto path=exeDir/"eot_deko_shaders.eotd";
  if(!archive->Open(path.string(),error)) {
    EOT_ERROR("[deko_shaders] {}: {}",path.string(),error);return false;
  }
  c.by_hash.reserve(g_shaderCacheEntryCount);
  for(size_t i=0;i<g_shaderCacheEntryCount;++i){
    auto &entry=g_shaderCacheEntries[i];
    entry.specConstantsMask &= 7u; // old spec bits; the NVK-only UBO flag is not a deko variant
    c.by_hash.emplace(entry.hash,&entry);c.canonical.emplace(entry.hash,entry.hash);
  }
  c.archive=archive;c.ready=true;
#ifdef EOT_DEKO_ULTIMATE
  if(eot::nx::deko::PerSlotSpecEnabled()) {
    auto spec_v4=std::make_shared<eot::nx::deko::ShaderArchive>();
    const auto v4path=exeDir/"eot_deko_shaders_v4.eotd";
    if(spec_v4->Open(v4path.string(),error)) {
      c.spec_v4=spec_v4;
      EOT_INFO("[deko_spec_v4] unified overlay ready: {} records, {} index bytes",spec_v4->EntryCount(),spec_v4->IndexBytes());
    } else EOT_WARN("[deko_spec_v4] {}: {}",v4path.string(),error);
    auto zc=std::make_shared<eot::nx::deko::ZstdDkshCache>();
    const auto zpath=exeDir/"eot_deko_spec_v4.bdkz";
    if(zc->OpenPacked(zpath.string(),error)) {
      EOT_INFO("[deko_spec_cache] zstd-dict DKSH v2 ready: {} records, dict={} bytes",zc->PackedCount(),zc->DictBytes());
    } else EOT_WARN("[deko_spec_cache] {}: {}",zpath.string(),error);
    const auto lpath=exeDir/"eot_deko_live_v4_p757.bdkc";
    std::string lerr;
    if(zc->OpenLive(lpath.string(),lerr)) {
      EOT_INFO("[deko_spec_cache] live SD cache ready: {}",lpath.string());
    } else EOT_WARN("[deko_spec_cache] live cache disabled: {}",lerr);
    c.zstd_cache=zc;
    eot::nx::deko::SetGlobalZstdCache(zc.get());
  }
#endif
  if(eot::nx::PixelSpecializationEnabled()) {
    auto formats=std::make_shared<eot::nx::deko::ShaderArchive>();
    const auto fpath=exeDir/"eot_deko_formats.eotd";
    if(formats->Open(fpath.string(),error)) {
      c.formats=formats;
      EOT_INFO("[deko_formats] overlay ready: {} records, {} index bytes; float-target specialization",formats->EntryCount(),formats->IndexBytes());
    } else if(!c.spec_v4) EOT_WARN("[deko_formats] {}: {}; using original shaders",fpath.string(),error);
  }
  if(c.formats) {
    auto textures=std::make_shared<eot::nx::deko::ShaderArchive>();
    const auto tpath=exeDir/"eot_deko_textures.eotd";
    if(textures->Open(tpath.string(),error)) c.textures=textures;
    EOT_INFO("[deko_textures] signed/bias/gamma overlay active={}",bool(c.textures));
  }
  if(eot::nx::deko::QueryTableEnabled()) {
    auto queries=std::make_shared<eot::nx::deko::ShaderArchive>();
    const auto qpath=exeDir/"eot_deko_queries.eotd";
    if(queries->Open(qpath.string(),error)) c.queries=queries;
    EOT_INFO("[deko_queries] LOD-zero table overlay active={}",bool(c.queries));
  }
  plume::SetDeko3DShaderCache(
    [archive,formats=c.formats,textures=c.textures,queries=c.queries,zc=c.zstd_cache](uint64_t key,std::vector<uint8_t>& code){
      if(zc && zc->Lookup(key,code))return true;
      std::string error;
      if(queries && queries->LookupCompiled(key,code,error))return true;
      if(textures && textures->LookupCompiled(key,code,error))return true;
      if(formats && formats->LookupCompiled(key,code,error))return true;
      return archive->LookupCompiled(key,code,error);
    },
    [zc=c.zstd_cache](uint64_t key,const std::vector<uint8_t>& code){
      if(zc) zc->StoreLive(key,code);
    });
  EOT_INFO("[deko_shaders] {} guest entries, {} archive records; index {} bytes; sources opened on demand",
      g_shaderCacheEntryCount,archive->EntryCount(),archive->IndexBytes());
  return true;
}
bool HasPlainTextureShader(u64 hash) {
  const auto& overlay=cache().textures;
  return overlay && overlay->ContainsShader(hash,static_cast<eot::nx::deko::ShaderOutput>(0));
}
bool HasSpecV4Shader(u64 hash, u32 output) {
  const auto& overlay=cache().spec_v4;
  return overlay && overlay->ContainsShader(hash,static_cast<eot::nx::deko::ShaderOutput>(output));
}
''')
    a = text.index('  u32 size = 0;', text.index('plume::RenderShader *GetHostShaderByHash('))
    b = text.index('  std::unique_ptr<plume::RenderShader> host;', a)
    text = text[:a] + '''  std::vector<u8> decoded;
  std::string error;
  const auto outKind=static_cast<eot::nx::deko::ShaderOutput>(variant);
  auto shader_archive=c.formats && c.formats->ContainsShader(hash,outKind) ? c.formats : c.archive;
  const auto v4m = is_pixel ? SpecMasksFor(hash) : SpecMasksV4{};
  const bool use_v4 = is_pixel && c.spec_v4 && v4m.hasV4 && (!v4m.txq || eot::nx::deko::QueryTableEnabled()) &&
                      c.spec_v4->ContainsShader(hash,outKind);
  if(use_v4) shader_archive=c.spec_v4;
  else if(effective) shader_archive=c.textures;
  else if(is_pixel && c.queries && c.queries->ContainsShader(hash,outKind))
    shader_archive=c.queries;
  if(!shader_archive || !shader_archive->LoadShader(hash,outKind,decoded,error)) {
    EOT_ERROR("[deko_shaders] missing shader {:016x} output {}: {}",hash,unsigned(variant),error);return nullptr;
  }
  const u8* bytes=decoded.data();const u32 size=static_cast<u32>(decoded.size());
''' + text[b:]
    text = replace(text, '    if (host)\n      host->setName(std::format("{:016x}", hash));', '''    if (host) {
      host->setName(std::format("{:016x}",hash));
      // Set before publishing the shader to any pipeline worker.
      plume::Deko3DShaderSetGuestSpecMask(host.get(),entry->specConstantsMask & 7u);
      plume::Deko3DShaderSetGlslLoader(host.get(),[archive=shader_archive,hash,variant]{
        std::vector<uint8_t> bytes;std::string error;
        if(!archive->LoadShader(hash,static_cast<eot::nx::deko::ShaderOutput>(variant),bytes,error))return std::string();
        plume::Deko3DShaderBlob header;std::memcpy(&header,bytes.data(),sizeof(header));
        return std::string(reinterpret_cast<const char*>(bytes.data()+sizeof(header)),header.glslSize);
      });
    }''')
    text = replace(text, '  const u32 effective = 0;\n  (void)spec_mask;',
                   '  const u32 effective = is_pixel && variant == VsVariant::Trimmed ? spec_mask & kPlainTextureSpec : 0;')
    return text


def adapt(text, name):
    text = text.replace('<plume_vulkan.h>', '<plume_deko3d.h>')
    if name == 'device.cpp':
        return adapt_device(text)
    if name == 'format.cpp':
        return adapt_format(text)
    if name == 'resolve.cpp':
        return adapt_resolve(text)
    if name == 'guest_shaders.cpp':
        return adapt_guest(text)
    if name == 'gpu_timing.cpp':
        text = text.replace('<plume_vulkan.h>', '<plume_deko3d.h>')
        text = replace(text, 'NVK_timestamp_scale=1.627', 'deko_timestamp_unit=ns')
        text = replace(text, '    if (average > 0.0 && total > average * 1.4 && total > average + 2.0) {',
                       '    if ((st.categories || Settings::DiagVerbosity() >= 2 || Settings::DiagHitch() > 0) && average > 0.0 && total > average * 1.4 && total > average + 2.0) {')
        text = between(text, '  auto *vk_pool = static_cast<plume::VulkanQueryPool *>(st.pool.get());', '\n#endif', '''  if (!st.pool->queryResults(st.used))
    return;
  const double timestamp_ms=1.0e-6; // queryResults already converts GPU ticks to nanoseconds
  const u64 *r=st.pool->getResults();
  const size_t n=std::min<size_t>(st.journal.size(),st.used);''')
    elif name == 'present.cpp':
        text = '#include "game_support.h"\n#include "texture_masks.h"\n#include <bit>\n' + text
        text = replace(text, '  EOT_INFO("[native_perf] ', '''  ObserveCombatWindow(p.frame_ms / n, p.gpu_ms / std::max(1u, p.gpu_frames), p.gpu_frames == p.frames);
#ifdef EOT_DEKO_ULTIMATE
  eot::nx::deko::NoteLivePerf(p.frame_ms / n, p.gpu_ms / std::max(1u, p.gpu_frames), p.capture_ms / n, p.draw_ms / n);
#endif
  EOT_INFO("[deko_texture_draws] plain={} perslot={} bools={} candidate={} in {} frames",plainSelections,perSlotSelections,boolSelections,textureCandidates,p.frames);
  plainSelections=perSlotSelections=boolSelections=textureCandidates=0;
  EOT_INFO("[native_perf] ''')
        text = text.replace('<plume_vulkan.h>', '<plume_deko3d.h>')
        text = between(text, '  auto *vk_queue = static_cast<plume::VulkanCommandQueue *>(s.queue.get());', '\n#endif',
                       '  dkQueueWaitIdle(static_cast<plume::Deko3DDevice*>(s.device.get())->queue);')
        text = replace(text, '''    plume::RenderPipeline *pso = GetBlitPipeline(s, plume::RenderFormat::B8G8R8A8_UNORM);
    cmd->setPipeline(pso);
    s.bound_pipeline = nullptr;
''', '')
        text = replace(text, '    pc.param1 = lut_index != kInvalidDescriptorIndex ? 2.0f : 1.0f;', '''    pc.param1 = lut_index != kInvalidDescriptorIndex ? 2.0f : 1.0f;
    plume::RenderPipeline *pso = nullptr;
    if (pc.extra[0] == 0.0f && pc.colorAdjust[3] == 0.0f && pc.param0 == 1.0f && pc.param1 >= 1.0f) {
      pso = GetDefaultPresentPipeline(s);
      if (pso) {
        const bool point_1to1 = std::fabs(static_cast<float>(front->host.width) / fit_w - 1.0f) < 0.01f &&
                                std::fabs(static_cast<float>(front->host.height) / fit_h - 1.0f) < 0.01f;
        pc.extra[1] = std::bit_cast<float>(point_1to1 ? 1u : 0u);
      }
    }
    if (!pso)
      pso = GetBlitPipeline(s, plume::RenderFormat::B8G8R8A8_UNORM);
    cmd->setPipeline(pso);
    s.bound_pipeline = nullptr;''')
    elif name == 'draw.cpp':
        text = '#include "constant_file.h"\n#include "game_support.h"\n#include "shared_abi.h"\n#include "texture_masks.h"\n' + text
        text = replace(text, '''        const bool srgb_view = gt->host.format == plume::RenderFormat::BC1_UNORM_SRGB ||
                               gt->host.format == plume::RenderFormat::BC2_UNORM_SRGB ||
                               gt->host.format == plume::RenderFormat::BC3_UNORM_SRGB;''',
                       '''        const bool srgb_view = gt->host.format == plume::RenderFormat::BC1_UNORM_SRGB ||
                               gt->host.format == plume::RenderFormat::BC2_UNORM_SRGB ||
                               gt->host.format == plume::RenderFormat::BC3_UNORM_SRGB ||
                               gt->host.format == plume::RenderFormat::R8G8B8A8_UNORM_SRGB;''')
        text = replace(text, '    UploadAlloc shared;\n    u64 sharedRing', '''    UploadAlloc shared;
    eot::nx::deko::SharedWords packedShared;
    u64 sharedRing''')
        text = replace(text, '    ViewportInfo vp;\n    u32 jitterIndex',
                       '''    TextureMasks masks{};
    bool plainTried=false;
    plume::RenderPipeline *plain=nullptr;
    struct SpecV4Slot { u32 z, y, b; plume::RenderPipeline *pipe; };
    SpecMasksV4 specV4{};
    SpecV4Slot v4Cache[4]{};
    u8 v4Count=0;
    ViewportInfo vp;
    u32 jitterIndex''')
        text = replace(text, '    fill.pipeline = pipeline;', '''    fill.pipeline = pipeline;
    fill.plain = nullptr;
    fill.plainTried = false;
    fill.v4Count = 0;
    fill.specV4 = SpecMasksFor(st.psHash);
#ifdef EOT_DEKO_ULTIMATE
    if (fill.specV4.hasV4 && (!eot::nx::deko::PerSlotSpecEnabled() ||
        (fill.specV4.txq && !eot::nx::deko::QueryTableEnabled()) ||
        !HasSpecV4Shader(st.psHash, st.velocity ? 3u : 0u)))
      fill.specV4 = {};
#else
    fill.specV4 = {};
#endif
    fill.masks = (fill.specV4.hasV4 || st.velocity) ? TextureMasks{} : TextureMasksFor(st.psHash);
    if ((fill.masks.y || fill.masks.z) && ((fill.masks.txq && !eot::nx::deko::QueryTableEnabled()) || !HasPlainTextureShader(st.psHash))) fill.masks = {};''')
        text = replace(text, '  if (pk.hasCameraVP)\n    taa::BeforeSceneConsumerDraw', '''  if (memo->specV4.hasV4 && (memo->specV4.y || memo->specV4.z || memo->specV4.boolMask)) {
    if (memo->specV4.y || memo->specV4.z) ++textureCandidates;
    const u32 ez = memo->specV4.z ? (sc.biasedTextures & memo->specV4.z) : UINT32_MAX;
    const u32 ey = memo->specV4.y ? (sc.sintTexcoords & memo->specV4.y) : UINT32_MAX;
    const u32 eb = memo->specV4.boolMask ? (sc.booleans[4] & memo->specV4.boolMask) : UINT32_MAX;
    plume::RenderPipeline *found = nullptr;
    for (u8 i = 0; i < memo->v4Count; ++i) {
      if (memo->v4Cache[i].z == ez && memo->v4Cache[i].y == ey && memo->v4Cache[i].b == eb) {
        found = memo->v4Cache[i].pipe;
        break;
      }
    }
    if (!found) {
      PipelineState sp = memo->st;
      sp.specV4Valid = 1;
      sp.texBiasZ = ez;
      sp.texBiasY = ey;
      sp.psBools = eb;
      found = GetOrCreatePipeline(s, sp);
      if (found) {
        if (memo->v4Count < 4)
          memo->v4Cache[memo->v4Count++] = {ez, ey, eb, found};
        else
          memo->v4Cache[3] = {ez, ey, eb, found};
      }
    }
    if (found) {
      pipeline = found;
      if (memo->specV4.y || memo->specV4.z) {
        const bool is_plain = (ez == 0u || ez == UINT32_MAX) && (ey == 0u || ey == UINT32_MAX);
        if (is_plain) ++plainSelections; else ++perSlotSelections;
      }
      if (memo->specV4.boolMask) ++boolSelections;
    }
  } else {
    if (memo->masks.y || memo->masks.z) ++textureCandidates;
    if ((memo->masks.y || memo->masks.z) && !(memo->masks.z & sc.biasedTextures) && !(memo->masks.y & sc.sintTexcoords)) {
      if (!memo->plainTried) {
        PipelineState plain = memo->st;
        plain.spec |= kPlainTextureSpec;
        plain.ps = GetHostShaderByHash(s, memo->st.psHash, plain.spec, true, false, VsVariant::Trimmed);
        if (plain.ps) memo->plain = GetOrCreatePipeline(s, plain);
        memo->plainTried = true;
      }
      if (memo->plain) {
        pipeline = memo->plain;
        ++plainSelections;
      }
    }
  }
  if (pk.hasCameraVP)
    taa::BeforeSceneConsumerDraw''')
        text = replace(text, '  bool dynamic_state_invalid = s.bound_pipeline == nullptr;', '''#ifdef EOT_DEKO_ULTIMATE
  if (plume::Deko3DRefreshPipeline(pipeline))
    s.bound_pipeline = nullptr;
#endif
  bool dynamic_state_invalid = s.bound_pipeline == nullptr;''')
        # Gate diagnostic morph vertex-buffer XXH3 hashing and shadow-caster debug snap in normal play.
        text = replace(text, '''    if (morph)
      NoteMorphStream(s, st_info, first, bytes);''', '''    if (morph && Settings::DiagVerbosity() >= 2)
      NoteMorphStream(s, st_info, first, bytes);''')
        text = replace(text, '''    if (!targets.colorCount && targets.depth) {
      struct Snap {''', '''    if (Settings::DiagVerbosity() >= 2 && !targets.colorCount && targets.depth) {
      struct Snap {''')
        # Upgrade ReplayMemo from 8-way linear FIFO to 128-slot (64x2) hash-indexed cache.
        text = replace(text, '''  constexpr u32 kReplayMemoWays = 8;
  static ReplayMemo memos[kReplayMemoWays];
  static u32 memo_next = 0;''', '''  constexpr u32 kReplayMemoSets = 64;
  constexpr u32 kReplayMemoWays = 2;
  static ReplayMemo memos[kReplayMemoSets][kReplayMemoWays];
  static u8 memo_next[kReplayMemoSets] = {};
  const u64 memo_key = (reinterpret_cast<uintptr_t>(vs) >> 4) ^
                       (reinterpret_cast<uintptr_t>(ps) * 0x9E3779B97F4A7C15ull) ^
                       (reinterpret_cast<uintptr_t>(layout) * 0xBF58476D1CE4E5B9ull);
  const u32 memo_set = static_cast<u32>((memo_key ^ (memo_key >> 16) ^ (memo_key >> 32)) & (kReplayMemoSets - 1));''')
        text = replace(text, '  for (ReplayMemo &m : memos) {', '  for (ReplayMemo &m : memos[memo_set]) {')
        text = replace(text, '    ReplayMemo &fill = memo ? *memo : memos[memo_next++ % kReplayMemoWays];',
                       '    ReplayMemo &fill = memo ? *memo : memos[memo_set][memo_next[memo_set]++ & (kReplayMemoWays - 1)];')
        # The capture cache keeps the logical register count and incremental byte-swapped
        # shadow buffer so partial dirty updates only swap dirty 64-byte blocks.
        text = replace(text, '''struct ConstFileCache {
  alignas(16) u8 bytes[256 * 16] = {};
  UploadAlloc alloc;''', '''struct ConstFileCache {
  alignas(16) u8 bytes[256 * 16] = {};
  alignas(16) u8 swapped[256 * 16] = {};
  UploadAlloc alloc;''')
        text = replace(text, '''  if (!UploadAllocate(bytes, kConstantBufferAlignment, out))
    return false;
  rex::memory::copy_and_swap_32_unaligned(out->cpu, reinterpret_cast<const u32 *>(src), regs * 4);
  if (refresh == ~0ull) {
    std::memcpy(c.bytes, src, bytes);
  } else {
    for (u64 m = refresh & in_file; m; m &= m - 1) {
      const u32 b = static_cast<u32>(std::countr_zero(m));
      std::memcpy(c.bytes + 64 * b, src + 64 * b, std::min(64u, bytes - 64 * b));
    }
  }''', '''  constexpr auto capacity = eot::nx::deko::FloatFileCapacity;
  if (!UploadAllocate(capacity, kConstantBufferAlignment, out))
    return false;
  if (refresh == ~0ull) {
    rex::memory::copy_and_swap_32_unaligned(c.swapped, reinterpret_cast<const u32 *>(src), regs * 4);
    std::memcpy(c.bytes, src, bytes);
  } else {
    for (u64 m = refresh & in_file; m; m &= m - 1) {
      const u32 b = static_cast<u32>(std::countr_zero(m));
      const u32 n = std::min(64u, bytes - 64 * b);
      rex::memory::copy_and_swap_32_unaligned(c.swapped + 64 * b, reinterpret_cast<const u32 *>(src + 64 * b), n / 4);
      std::memcpy(c.bytes + 64 * b, src + 64 * b, n);
    }
  }
  std::memcpy(out->cpu, c.swapped, bytes);
  std::memset(static_cast<u8 *>(out->cpu) + bytes, 0, capacity - bytes);''')
        text = replace(text, '  c.regs = regs;\n  s.perf.constant_bytes += bytes;',
                       '  c.regs = regs;\n  s.perf.constant_bytes += capacity;')
        text = replace(text, '    if (!UploadBytes(&sc, sizeof(sc), kConstantBufferAlignment, &shared_alloc)) {', '''    eot::nx::deko::SharedWords packed;
    if (!eot::nx::deko::PackSharedWords(std::bit_cast<eot::nx::deko::SharedWords>(sc), packed) ||
        !UploadBytes(packed.data(), sizeof(packed), kConstantBufferAlignment, &shared_alloc)) {''')
        text = replace(text, '''  if (((vs->entry->specConstantsMask & eot::nx::kShaderUniformSpec) ||
       (ps && (ps->entry->specConstantsMask & eot::nx::kShaderUniformSpec))) &&
      !eot::nx::ShaderUniformBind(s, pk.vs_consts, pk.ps_consts, shared_alloc)) {''',
                       '  if (!eot::nx::ShaderUniformBind(s, pk.vs_consts, pk.ps_consts, shared_alloc)) {')
        # Three physical-address push words are obsolete; helper push constants
        # at byte 24 remain owned by the backend's UBO 5 push implementation.
        text = replace(text, '''    const u64 address = alloc.gpuVa;
    cmd->setGraphicsPushConstants(kGuestPushConstantRangeIndex, &address, r * static_cast<u32>(sizeof(u64)),
                                  static_cast<u32>(sizeof(u64)));''', '    (void)alloc; (void)r;')
        text = replace(text, '''        (spec & vs->entry->specConstantsMask & eot::nx::kShaderUniformSpec) != 0,
        ps && (spec & ps->entry->specConstantsMask & eot::nx::kShaderUniformSpec) != 0);''',
                       '        true, ps != nullptr);')
        text = replace(text, '''    eot::nx::deko::SharedWords packed;
    if (!eot::nx::deko::PackSharedWords(std::bit_cast<eot::nx::deko::SharedWords>(sc), packed) ||
        !UploadBytes(packed.data(), sizeof(packed), kConstantBufferAlignment, &shared_alloc))''',
                       '''    auto &packed = memo->packedShared;
    memo->sharedRing = ~0ull;
    if (!eot::nx::deko::PackSharedWords(std::bit_cast<eot::nx::deko::SharedWords>(sc), packed) ||
        !UploadBytes(packed.data(), sizeof(packed), kConstantBufferAlignment, &shared_alloc))''')
        text = replace(text, '''  const u32 index_count = pk.index_count;
  if (pk.rectList)''', '''  const u32 index_count = pk.index_count;
  // The commands consume texture handles synchronously while recording.
  plume::Deko3DSetSharedWords(cmd, memo->packedShared.data(), kSharedTextureBytes);
  if (pk.rectList)''')
        text = replace(text, '''  for (u32 slot = 0; slot < 16; ++slot) {
    if (!(texture_mask & (1u << slot)))
      continue;''', '''  for (u32 slot_bits = texture_mask & 0xFFFFu; slot_bits; slot_bits &= slot_bits - 1u) {
    const u32 slot = static_cast<u32>(std::countr_zero(slot_bits));''')
        text = replace(text, '''  lap(s.perf.record_ms);
  DrainHostDebugMessages(s, "draw");''', '''  plume::Deko3DSetSharedWords(cmd, nullptr, 0);
  lap(s.perf.record_ms);
  DrainHostDebugMessages(s, "draw");''')
    elif name == 'taa.cpp':
        text = '#include <plume_deko3d.h>\n' + text
        text = replace(text, '    cmd->setGraphicsRootDescriptor(plume::RenderBufferReference(alloc.buffer, alloc.offset), 0);',
                       '    plume::Deko3DBindUniform(cmd,4,alloc.gpuVa,static_cast<uint32_t>(alloc.size));')
    elif name == 'pipeline_cache.cpp':
        text = '#include "early_depth.h"\n#include "game_support.h"\n#include "texture_masks.h"\n' + text
        text = replace(text, '  st.spec &= ~eot::nx::kShaderUniformSpec;', '''  st.spec &= ~eot::nx::kShaderUniformSpec;
  if (st.spec & kPlainTextureSpec) {
    const auto m = TextureMasksFor(st.psHash);
    if (st.velocity || !(m.y || m.z) || (m.txq && !eot::nx::deko::QueryTableEnabled()) ||
        !HasPlainTextureShader(st.psHash)) return PsoBuildResult::Skipped;
  }''')
        text = replace(text, '  CanonicalizePipelineState(st, spec_mask, st.layout->streamMask);',
                       '  CanonicalizePipelineState(st, spec_mask | kPlainTextureSpec, st.layout->streamMask);')
        a = text.index('  const plume::RenderSpecConstant spec_constants[]{')
        b = text.index('\n#endif', a)
        text = text[:a] + '''  const auto keeps=[](const plume::RenderStencilFaceDesc& face){
    return face.passOp==plume::RenderStencilOp::KEEP && face.failOp==plume::RenderStencilOp::KEEP &&
           face.depthFailOp==plume::RenderStencilOp::KEEP;
  };
  const bool early=eot::nx::deko::EarlyDepthEnabled() && eot::nx::deko::EarlyDepthSafe(
      st.depthWrite,st.stencilEnable,st.stencilWriteMask,keeps(st.stencilFront),keeps(st.stencilBack));
  u32 out_const = eot::nx::PixelOutputConstant(st.rtFormats[0],st.rtCount,
      eot::nx::PixelSpecializationEnabled(),st.layout?st.layout->packedDec3:0u);
#ifdef EOT_DEKO_ULTIMATE
  if (out_const == UINT32_MAX && eot::nx::PixelSpecializationEnabled() && st.rtCount &&
      st.rtFormats[0] == plume::RenderFormat::R10G10B10A2_UNORM &&
      !(st.layout && (st.layout->packedDec3 & 0xc0000000u)))
    out_const = 0x40000000u; // exact k_2_10_10_10: no gamma encode (bit 31=0), clamp on (bit 30=1)
#endif
  const plume::RenderSpecConstant spec_constants[]{
      plume::RenderSpecConstant(0,st.spec),
      plume::RenderSpecConstant(1,out_const),
      plume::RenderSpecConstant(2,early?1u:0u),
      plume::RenderSpecConstant(950,st.specV4Valid?st.texBiasZ:UINT32_MAX),
      plume::RenderSpecConstant(951,st.specV4Valid?st.texBiasY:UINT32_MAX),
      plume::RenderSpecConstant(1000,st.specV4Valid?st.psBools:UINT32_MAX)};
  desc.specConstants=spec_constants;desc.specConstantsCount=6;
''' + text[b:]
    elif name == 'render_thread.cpp':
        # On Switch's 3-core CPU, avoid busy-spinning while producer/guest threads compete for cores,
        # and replace std::stable_sort (heap temp buffer + memmove) with zero-alloc static-scratch stable sort.
        text = replace(text, 'constexpr u32 kIdleSpins = 4000;', 'constexpr u32 kIdleSpins = 64;')
        text = replace(text, 'constexpr f64 kSortFillMs = 0.08;', 'constexpr f64 kSortFillMs = 0.0;')
        text = replace(text, '''      std::stable_sort(sort_order, sort_order + run,
                       [&](u32 a, u32 b) { return sort_keys[a] < sort_keys[b]; });''', '''      if (run <= 24) {
        for (u32 i = 1; i < run; ++i) {
          const u32 idx = sort_order[i];
          const u64 k = sort_keys[idx];
          u32 j = i;
          while (j > 0 && sort_keys[sort_order[j - 1]] > k) {
            sort_order[j] = sort_order[j - 1];
            --j;
          }
          sort_order[j] = idx;
        }
      } else {
        static u32 sort_tmp[kSortWindow];
        u32 *src = sort_order;
        u32 *dst = sort_tmp;
        for (u32 width = 1; width < run; width <<= 1) {
          for (u32 left = 0; left < run; left += width << 1) {
            const u32 mid = std::min(left + width, run);
            const u32 right = std::min(left + (width << 1), run);
            u32 a = left, b = mid, out = left;
            while (a < mid && b < right)
              dst[out++] = (sort_keys[src[a]] <= sort_keys[src[b]]) ? src[a++] : src[b++];
            while (a < mid)
              dst[out++] = src[a++];
            while (b < right)
              dst[out++] = src[b++];
          }
          std::swap(src, dst);
        }
        if (src != sort_order)
          std::memcpy(sort_order, src, run * sizeof(u32));
      }''')
    elif name == 'settings.cpp':
        text = replace(text, '.allowed({"native", "720p", "1080p", "1440p", "2160p", "display"})',
                       '.allowed({"480p", "540p", "native", "720p", "900p", "1080p", "1440p", "2160p", "display"})')
    elif name == 'memory_report.cpp':
        text = text.replace('#include <plume_vulkan.h>', '')
        text = replace(text, '  case plume::RenderFormat::R16G16B16A16_UNORM: return "RGBA16";',
                       '  case plume::RenderFormat::R16G16B16A16_UNORM: return "RGBA16";\n  case plume::RenderFormat::R10G10B10A2_UNORM: return "RGB10A2";')
        text = between(text, 'namespace eot::nx {\nvoid LogGpuMemory(', 'namespace eot::gpu {', '')
    return text


def default_present_source(source):
    # Specialize inputs guaranteed by present.cpp's default dispatch:
    # rect=(0,0,1,1), extra[0]=0, colorAdjust[3]=0, param0=1, param1>=1.
    # Also replace the per-pixel textureSize() TXQ + dFdx/dFdy sampler choice
    # with CPU-computed sampler index in eotHostPush.v[4].w (pc.extra[1]).
    rect_mix = 'mix((uintBitsToFloat(uvec4(eotHostPush.v[2].z,eotHostPush.v[2].w,eotHostPush.v[3].x,eotHostPush.v[3].y))).xy, (uintBitsToFloat(uvec4(eotHostPush.v[2].z,eotHostPush.v[2].w,eotHostPush.v[3].x,eotHostPush.v[3].y))).zw, in_var_TEXCOORD)'
    txq_stmt = '    uvec2 _106 = uvec2(textureSize(sampler2D(uvec2(uint(eotHostPush.v[1].z), 0u)), 0));\n'
    deriv_tex = 'texture(sampler2D(dkh((eotHostPush.v[1].z), uint(all(lessThan(abs(vec2(dFdx(_105.x) * float(_107), dFdy(_105.y) * float(_108)) - vec2(1.0)), vec2(0.00999999977648258209228515625)))))), _105)'
    extra = '(uintBitsToFloat(uvec4(eotHostPush.v[4].z,eotHostPush.v[4].w,eotHostPush.v[5].x,eotHostPush.v[5].y))).x'
    adjust = '(uintBitsToFloat(uvec4(eotHostPush.v[3].z,eotHostPush.v[3].w,eotHostPush.v[4].x,eotHostPush.v[4].y))).w'
    alpha = '(uintBitsToFloat(eotHostPush.v[2].y))'
    for expr, value in [
        (rect_mix, 'in_var_TEXCOORD'),
        (txq_stmt, '    uvec2 _106 = uvec2(1u);\n'),
        (deriv_tex, 'textureLod(sampler2D(dkh((eotHostPush.v[1].z), (eotHostPush.v[4].w))), _105, 0.0)'),
        (extra, '0.0'),
        (adjust + ' > 0.0', 'false'),
        ('(uintBitsToFloat(eotHostPush.v[2].x))', '1.0'),
        (alpha + ' < 0.5', 'false'),
        (alpha + ' > 0.5', 'true'),
    ]:
        source = replace(source, expr, value)
    return source


def compile_helper_fragment(output, name, source):
    fragment = output / 'shaders' / f'{name}.frag'
    write(fragment, source)
    dksh = fragment.with_suffix('.dksh')
    env = dict(os.environ, UAM_BANJO_FLAGS='1471')
    env['PATH'] = 'F:/msys2/mingw64/bin;' + env['PATH']
    uam = UAM_EXE if UAM_EXE.is_file() else (ROOT / 'out/deko-tools/uam/uam.exe')
    result = subprocess.run([uam, '-s', 'frag', '-o', dksh, fragment],
                            env=env, check=True, capture_output=True, text=True)
    if result.stdout.strip() or result.stderr.strip():
        raise ValueError(f'UAM {name} shader diagnostic: ' + result.stdout + result.stderr)
    glsl = fragment.read_bytes()
    code = dksh.read_bytes()
    blob = struct.pack('<4I', 0x334b4442, 4, len(glsl), len(code)) + glsl + code
    write(fragment.with_suffix('.h'),
          f'#pragma once\nalignas(16) static const unsigned char g_{name}_deko[]={{' + ','.join(map(str, blob)) + '};\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sources', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--version', default='0.5.0-dev7')
    args = ap.parse_args()
    units = []
    hashes = {}
    texture_report = json.loads((ROOT / 'out/deko-texture-overlay-v3/report.json').read_text(encoding='utf-8'))
    cases = [f"    case 0x{row['hash']}ull: return {{{row['masks']['y']}u,{row['masks']['z']}u,{'true' if row.get('uses_txq') else 'false'}}};"
             for row in texture_report['shaders']]
    v4_cases = []
    v4_report_path = ROOT / 'out/deko-spec-v4-p757/report.json'
    if v4_report_path.is_file():
        v4_report = json.loads(v4_report_path.read_text(encoding='utf-8'))
        seen_h = set()
        for row in v4_report['shaders']:
            if row['output'] != 0 or row['hash'] in seen_h:
                continue
            seen_h.add(row['hash'])
            v4_cases.append(
                f"    case 0x{row['hash']}ull: return {{{row['mask_y']}u,{row['mask_z']}u,{row['mask_bool']}u,"
                f"{'true' if row['uses_txq'] else 'false'},true}};"
            )
    write(args.output / 'texture_masks.h', '''#pragma once
#include <cstdint>
namespace eot::gpu {
void ObserveCombatWindow(double wallMs,double gpuMs,bool complete);
inline std::uint64_t textureCandidates=0, plainSelections=0, perSlotSelections=0, boolSelections=0; // render thread only
constexpr std::uint32_t kPlainTextureSpec=1u<<30;
struct TextureMasks { std::uint32_t y,z; bool txq; };
struct SpecMasksV4 { std::uint32_t y,z,boolMask; bool txq,hasV4; };
bool HasPlainTextureShader(std::uint64_t hash);
bool HasSpecV4Shader(std::uint64_t hash, std::uint32_t output);
constexpr TextureMasks TextureMasksFor(std::uint64_t hash) {
  switch(hash) {
''' + '\n'.join(cases) + '''
    default: return {};
  }
}
constexpr SpecMasksV4 SpecMasksFor(std::uint64_t hash) {
  switch(hash) {
''' + '\n'.join(v4_cases) + '''
    default: return {};
  }
}
}
''')
    # Override PipelineState header for deko3d to carry per-slot/boolean v4 spec words in the PSO key.
    pc_hdr = (ROOT / 'sources/EdgeOfTimeRecomp/src/gpu/pipeline/pipeline_cache.h').read_text(encoding='utf-8')
    pc_hdr = replace(pc_hdr, '  bool velocity;\n};',
                     '  bool velocity;\n  u8 specV4Valid;\n  u32 texBiasZ;\n  u32 texBiasY;\n  u32 psBools;\n};')
    write(args.output / 'gpu/pipeline/pipeline_cache.h', pc_hdr)

    for line in args.sources.read_text(encoding='utf-8').splitlines():
        source = Path(line)
        snapshot = SNAP / source.relative_to(ROOT)
        if snapshot.exists() and source.read_bytes() != snapshot.read_bytes():
            raise ValueError('native Vulkan reference differs from 0.4.20 snapshot: ' + str(source))
        text = source.read_text(encoding='utf-8')
        target = args.output / source.name
        hashes[str(source.relative_to(ROOT))] = hashlib.sha256(source.read_bytes()).hexdigest()
        write(target, adapt(text, source.name))
        units.append(str(target).replace('\\', '/'))
    backend = (ROOT / 'sources/EdgeOfTimeRecomp/src/gpu/backend.h').read_text(encoding='utf-8')
    backend = backend.replace('plume::RenderShaderFormat::SPIRV;', 'plume::RenderShaderFormat::DEKO3D;').replace('g_##name##_spirv', 'g_##name##_deko')
    write(args.output / 'gpu/backend.h', backend)
    write(args.output / 'graphics_libraries.h', '#pragma once\nnamespace eot::nx { void GraphicsLibrariesBeginGameplay(); void ReportGraphicsLibraries(); }\n')
    write(args.output / 'pipeline_cache.h', '''#pragma once
#include <string>
#include <vector>
namespace eot::nx {
bool PipelineCacheEnabled(); bool PipelinePrewarmEnabled();
std::string ObservedPipelineName();
void QueuePipelineRecords(const std::string&,const std::string&,std::vector<std::string>&);
}
''')
    options = (ROOT / 'native/renderer_options.cpp').read_text(encoding='utf-8')
    options = replace(options, 'REXCVAR_DEFINE_BOOL(eot_switch_pixel_specialization, false,',
                      'REXCVAR_DEFINE_BOOL(eot_switch_pixel_specialization, true,')
    write(args.output / 'renderer_options.cpp', options)
    # The frontend's include names are retained; only the separate deko target
    # sees these BDK3 helper arrays and the DEKO3D blob symbol convention.
    helpers = json.loads((ROOT / 'out/deko-host-shaders/report.json').read_text(encoding='utf-8'))
    if helpers['compiled'] != 15 or helpers['failed']:
        raise ValueError('helper shader proof missing')
    for name in helpers['shaders']:
        source = ROOT / f'out/deko-host-shaders/{name}.glsl'
        name = source.stem
        glsl = source.read_bytes()
        dksh = source.with_suffix('.dksh').read_bytes()
        stage = 0 if name.endswith('_vs') else 4
        blob = struct.pack('<4I', 0x334b4442, stage, len(glsl), len(dksh)) + glsl + dksh
        write(args.output / f'shaders/{name}.hlsl.spirv.h',
              f'#pragma once\nalignas(16) static const unsigned char g_{name}_deko[]={{' + ','.join(map(str, blob)) + '};\n')
    original = (ROOT / 'out/deko-host-shaders/blit_ps.glsl').read_text(encoding='utf-8')
    compile_helper_fragment(args.output, 'present_default', default_present_source(original))
    resolve = (ROOT / 'native/deko3d/shaders/resolve_copy.frag').read_text(encoding='utf-8')
    compile_helper_fragment(args.output, 'resolve_copy', resolve)
    app = (ROOT / 'native/main.cpp').read_text(encoding='utf-8')
    app = app.replace('<plume_vulkan.h>', '<plume_deko3d.h>')
    app = app.replace('"pipeline_cache.h"', '"game_support.h"\n#ifdef EOT_DEKO_ULTIMATE\n#include "port_menu.h"\n#endif')
    app = app.replace('eot_native_boot', 'eot_native_deko').replace('0.4.20', args.version).replace('Plume/NVK', 'Plume/deko3d')
    app = replace(app, '    eot::nx::InitRendererOptions();', '    eot::nx::deko::RequestHandheldClock();\n    eot::nx::InitRendererOptions();')
    app = app.replace('cache-native', 'cache-deko').replace('native Vulkan device', 'native deko3d device')
    app = app.replace('eot_switch_pipeline_libraries = true', 'eot_switch_pipeline_libraries = false')
    app = app.replace('eot_switch_postprocess_specialization = true', 'eot_switch_postprocess_specialization = false')
    app = app.replace('eot_switch_pixel_specialization = false', 'eot_switch_pixel_specialization = true')
    app = app.replace('eot_switch_fps_counter = true', 'eot_switch_fps_counter = false')
    app = app.replace('audio_mute = false', 'audio_mute = false\naudio_maxqframes = 16\naudio_switch_frames_in_queue = 24\naudio_xma_kick_wake_idle_only = true\nkernel_handle_lookup_striped = true\nkernel_critsec_direct_futex = true\nmasseffect_io_window_kb = 1024\neot_port_menu_combo = "lr_minus"')
    app = app.replace('    EOT_INFO("[native_boot] GPU allocator: shared SDK VMA 3.3.0 (single implementation)");',
                      '    EOT_INFO("[deko_boot] GPU allocator: deko3d; lazy GLSL sources; indexed + zstd-dict DKSH cache");')
    app = replace(app, '  std::unique_ptr<rex::ui::ImmediateDrawer> OnCreateImmediateDrawer() override {\n    return eot::gpu::CreateOverlayDrawer();\n  }',
                  '''  std::unique_ptr<rex::ui::ImmediateDrawer> OnCreateImmediateDrawer() override {
    return eot::gpu::CreateOverlayDrawer();
  }
#ifdef EOT_DEKO_ULTIMATE
  void OnCreateDialogs(rex::ui::ImGuiDrawer* drawer) override {
    eot::nx::deko::InitPortMenu(drawer, rex::filesystem::GetExecutableFolder() / "eot_native_deko.toml");
  }
#endif''')
    app = replace(app, '    eot::nx::BeginBootProgress();',
                  '''#ifdef EOT_DEKO_ULTIMATE
    eot::gpu::SetOverlayDrawHook([this](plume::RenderCommandList* cmd, plume::RenderFramebuffer* fb,
                                        uint32_t width, uint32_t height) {
      if (!imgui_drawer() || !eot::nx::deko::PortMenuWantsDraw() || eot::gpu::Video::IsShuttingDown())
        return;
      eot::gpu::OverlayVideoLockScope lock_scope;
      eot::gpu::OverlayDrawContext ctx(width, height, cmd, fb);
      imgui_drawer()->Draw(ctx);
    });
#endif
    eot::nx::BeginBootProgress();''')
    app = replace(app, '      eot::nx::ShutdownPipelineCache(static_cast<plume::VulkanDevice*>(device)->vk);',
                  '      dkQueueWaitIdle(static_cast<plume::Deko3DDevice*>(device)->queue);')
    app = replace(app, '    eot::gpu::Video::Shutdown();\n    if(auto* device',
                  '''#ifdef EOT_DEKO_ULTIMATE
    eot::gpu::SetOverlayDrawHook({});
    eot::nx::deko::ShutdownPortMenu();
#endif
    eot::gpu::Video::Shutdown();
    eot::nx::deko::StopRecordWriter();
    if(auto* device''')
    write(args.output / 'main.cpp', app)
    write(args.output / 'sources.cmake', 'set(EOT_DEKO_RENDERER_SOURCES\n' + ''.join('    "' + p + '"\n' for p in units) + ')\n')
    write(args.output / 'adapter.json', json.dumps({'input_sha256': hashes, 'backend': 'deko3d', 'gameplay_validated': False}, indent=2) + '\n')


if __name__ == '__main__':
    main()
