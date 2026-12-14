"""Checked Switch scene-depth/ZCULL adapters; leave pinned upstream sources intact."""
from pathlib import Path
import argparse, hashlib
def read(path): return path.read_text(encoding="utf-8")
def checked(path, digest):
    t = read(path)
    if hashlib.sha256(t.encode()).hexdigest() != digest:
        raise ValueError("Review changed ZCULL adapter input: " + str(path))
    return t
def replace(t, old, new):
    if t.count(old) != 1: raise ValueError("ZCULL edit must match once: " + old[:90])
    return t.replace(old, new)
def write(path, text):
    if not path.exists() or read(path) != text: path.write_text(text, encoding="utf-8", newline="\n")
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    a=ap.parse_args(); root=a.root; out=a.output
    upstream=root/"sources/EdgeOfTimeRecomp"
    original=checked(upstream/"thirdparty/plume/plume_vulkan.cpp",
        "dd2cd503e2ae9740c929c5fc982064633f8b4ab340e829b531721ad82609bf7a")
    expected=original.replace("#define VMA_IMPLEMENTATION\n",
        "// VMA 3.3.0 is implemented once by the SDK. Use its public C API.\n")
    cpp=read(out/"plume_vulkan.cpp")
    if cpp != expected: raise ValueError("ZCULL requires exactly the checked single-VMA source")
    hdr=checked(upstream/"thirdparty/plume/plume_vulkan.h",
        "eb873e280b988486b9bba33635929defab474e9e3e386560e4fd116fff16d6c0")
    surf=checked(upstream/"src/gpu/surfaces.cpp",
        "3170000013b68c6be7424354341f6a2b85e3f1bb0e1a35153baaf37dcd078e2b")
    cpp=replace(cpp, '#include "plume_vulkan.h"', '#include "plume_vulkan.h"\n#include "zcull_policy.h"')
    cpp=replace(cpp,
        "imageInfo.usage |= (desc.flags & RenderTextureFlag::STORAGE) ? VK_IMAGE_USAGE_STORAGE_BIT : 0;",
        """imageInfo.usage |= (desc.flags & RenderTextureFlag::STORAGE) ? VK_IMAGE_USAGE_STORAGE_BIT : 0;
        imageInfo.usage = eot::nx::TextureUsage(imageInfo.usage, desc.flags, VK_IMAGE_USAGE_TRANSFER_DST_BIT);""")
    hdr=replace(hdr, "VkFramebuffer vk = VK_NULL_HANDLE;\n        VkRenderPass renderPass = VK_NULL_HANDLE;",
        "VkFramebuffer vk = VK_NULL_HANDLE;\n        VkRenderPass renderPass = VK_NULL_HANDLE;\n        VkRenderPass depthClearPasses[4]{};")
    cpp=replace(cpp, """        VkFramebufferCreateInfo fbInfo = {};
        fbInfo.sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO;
        fbInfo.renderPass = renderPass;""", """        // Compatible passes differ ONLY in depth/stencil load operations.
        // Color LOAD, stencil-only/depth-only preservation and STORE remain unchanged.
        if (depthAttachment && !depthAttachmentReadOnly &&
            (depthAttachment->desc.flags & eot::nx::kDepthAttachmentOnly)) {
            for (uint32_t mask = 1; mask <= 3; ++mask) {
                const VkAttachmentDescription saved = attachments.back();
                if (mask & 1) attachments.back().loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
                if (mask & 2) attachments.back().stencilLoadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
                res = vkCreateRenderPass(device->vk, &passInfo, nullptr, &depthClearPasses[mask]);
                attachments.back() = saved;
                if (res != VK_SUCCESS) {
                    fprintf(stderr, "[nx_zcull] clear pass creation failed: 0x%X\\n", res);
                    return;
                }
            }
        }

        VkFramebufferCreateInfo fbInfo = {};
        fbInfo.sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO;
        fbInfo.renderPass = renderPass;""")
    cpp=replace(cpp, """    VulkanFramebuffer::~VulkanFramebuffer() {
        if (vk != VK_NULL_HANDLE) {""", """    VulkanFramebuffer::~VulkanFramebuffer() {
        for (VkRenderPass pass : depthClearPasses) {
            if (pass != VK_NULL_HANDLE) vkDestroyRenderPass(device->vk, pass, nullptr);
        }
        if (vk != VK_NULL_HANDLE) {""")
    anchor="""    void VulkanCommandList::clearDepthStencil(bool clearDepth, bool clearStencil, float depthValue, uint32_t stencilValue, const RenderRect *clearRects, uint32_t clearRectsCount) {
        assert(targetFramebuffer != nullptr);
        assert((clearRectsCount == 0) || (clearRects != nullptr));

        checkActiveRenderPass();"""
    replacement=anchor.removesuffix("        checkActiveRenderPass();")+'''        const VulkanTexture *depth = targetFramebuffer->depthAttachment;
        const uint32_t mask = depth ? eot::nx::ClearPassMask(
            depth->desc.flags, targetFramebuffer->depthAttachmentReadOnly, clearDepth, clearStencil,
            clearRectsCount, targetFramebuffer->width, targetFramebuffer->height,
            uint32_t(depth->desc.width), depth->desc.height) : 0;
        if (mask && targetFramebuffer->depthClearPasses[mask] != VK_NULL_HANDLE) {
            endActiveRenderPass();
            // Load-op variants must remain compatible with the pipeline/base pass.
            // Synchronize outside the pass; do not change subpass dependencies.
            VkMemoryBarrier barrier = {};
            barrier.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER;
            barrier.srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT | VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
            barrier.dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_READ_BIT | VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT |
                VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT | VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
            const VkPipelineStageFlags stages = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT |
                VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT | VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT;
            vkCmdPipelineBarrier(vk, stages, stages, VK_DEPENDENCY_BY_REGION_BIT, 1, &barrier, 0, nullptr, 0, nullptr);
            std::vector<VkClearValue> values(targetFramebuffer->colorAttachments.size() + 1);
            values.back().depthStencil = {depthValue, stencilValue};
            VkRenderPassBeginInfo info = {};
            info.sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO;
            info.renderPass = targetFramebuffer->depthClearPasses[mask];
            info.framebuffer = targetFramebuffer->vk;
            info.renderArea.extent = {targetFramebuffer->width, targetFramebuffer->height};
            info.clearValueCount = uint32_t(values.size());
            info.pClearValues = values.data();
            vkCmdBeginRenderPass(vk, &info, VK_SUBPASS_CONTENTS_INLINE);
            activeRenderPass = info.renderPass;
            static uint32_t reported = 0;
            if (reported++ < 6)
                fprintf(stderr, "[nx_zcull] load-clear mask=%u depth=%g stencil=%u size=%ux%u\\n",
                        mask, depthValue, stencilValue, info.renderArea.extent.width, info.renderArea.extent.height);
            return;
        }

        // Rectangular clears and ineligible images retain the original attachment path.
        checkActiveRenderPass();'''
    cpp=replace(cpp,anchor,replacement)
    cpp=replace(cpp, """        const VulkanBuffer *srcBuffer = static_cast<const VulkanBuffer *>(srcLocation.buffer);
        if ((dstLocation.type""", """        const VulkanBuffer *srcBuffer = static_cast<const VulkanBuffer *>(srcLocation.buffer);
        if (dstTexture && (dstTexture->desc.flags & eot::nx::kDepthAttachmentOnly)) {
            // Never emit a Vulkan-invalid transfer if this invariant is broken.
            fprintf(stderr, "[nx_zcull] ERROR: transfer destination is attachment-only depth\\n");
            std::abort();
        }
        if ((dstLocation.type""")
    surf=replace(surf, '#include "gpu/surfaces.h"', '#include "gpu/surfaces.h"\n#include "zcull_policy.h"')
    surf=replace(surf,
        "  desc.multisampling.sampleCount = static_cast<plume::RenderSampleCounts>(host.sampleCount);",
        """  if (eot::nx::SceneDepthEligible(eot::nx::ZcullEnabled(), surf.isDepth, surf.width,
                                  surf.height, host.sampleCount, s.host_msaa_samples)) {
    desc.flags |= eot::nx::kDepthAttachmentOnly;
    EOT_INFO("[nx_zcull] main scene depth {}x{}, attachment writes only", host.width, host.height);
  }
  desc.multisampling.sampleCount = static_cast<plume::RenderSampleCounts>(host.sampleCount);""")
    surf=replace(surf, """void SurfaceRedirectBegin(VideoState &s, GuestSurface &surf) {
  if (surf.redirectPassFrame""", """void SurfaceRedirectBegin(VideoState &s, GuestSurface &surf) {
  // Keep eligible main depth in its own image; don't import atlas shader depth
  // into its hierarchy. Shadow/atlas redirection remains available as before.
  if (surf.host.desc.flags & eot::nx::kDepthAttachmentOnly)
    return;
  if (surf.redirectPassFrame""")
    write(out/"plume_vulkan.cpp",cpp)
    write(out/"plume_vulkan.h",hdr)
    write(out/"surfaces.cpp",surf)
    print("Checked scene ZCULL: attachment-only usage, compatible load-clear passes, no depth imports")
if __name__=="__main__": main()
