// SPDX-License-Identifier: GPL-3.0-or-later
// Execute extracted, actual Plume methods against recording Vulkan entry points.
// These checks verify emitted operations, not GPU pixels or Maxwell behavior.
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <vector>
#include <vulkan/vulkan.h>
#include "plume_render_interface_types.h"
#include "zcull_policy.h"

struct Pass { std::vector<VkAttachmentDescription> attachments; std::vector<VkSubpassDependency> deps; };
static std::vector<Pass> passes;
static std::vector<VkRenderPass> destroyed;
static int begins=0,ends=0,clears=0,checks=0,barriers=0;
static VkRenderPass lastPass{};
static std::vector<VkClearValue> lastValues;
static VkClearAttachment lastClear{};
static std::vector<VkClearRect> lastRects;
static VkExtent2D lastArea{};
extern "C" VKAPI_ATTR VkResult VKAPI_CALL vkCreateRenderPass(VkDevice,const VkRenderPassCreateInfo* info,const VkAllocationCallbacks*,VkRenderPass* out) {
  Pass p; p.attachments.assign(info->pAttachments,info->pAttachments+info->attachmentCount);
  if(info->dependencyCount) p.deps.assign(info->pDependencies,info->pDependencies+info->dependencyCount);
  passes.push_back(p); *out=reinterpret_cast<VkRenderPass>(passes.size()); return VK_SUCCESS;
}
extern "C" VKAPI_ATTR VkResult VKAPI_CALL vkCreateFramebuffer(VkDevice,const VkFramebufferCreateInfo* info,const VkAllocationCallbacks*,VkFramebuffer* out) {
  assert(info->attachmentCount>0); *out=reinterpret_cast<VkFramebuffer>(1); return VK_SUCCESS;
}
extern "C" VKAPI_ATTR void VKAPI_CALL vkDestroyFramebuffer(VkDevice,VkFramebuffer,const VkAllocationCallbacks*) {}
extern "C" VKAPI_ATTR void VKAPI_CALL vkDestroyRenderPass(VkDevice,VkRenderPass pass,const VkAllocationCallbacks*) { destroyed.push_back(pass); }
extern "C" VKAPI_ATTR void VKAPI_CALL vkCmdBeginRenderPass(VkCommandBuffer,const VkRenderPassBeginInfo* info,VkSubpassContents) {
  ++begins;lastPass=info->renderPass;lastArea=info->renderArea.extent;
  lastValues.clear();if(info->clearValueCount) lastValues.assign(info->pClearValues,info->pClearValues+info->clearValueCount);
}
extern "C" VKAPI_ATTR void VKAPI_CALL vkCmdEndRenderPass(VkCommandBuffer) { ++ends; }
extern "C" VKAPI_ATTR void VKAPI_CALL vkCmdClearAttachments(VkCommandBuffer,uint32_t n,const VkClearAttachment* a,uint32_t nr,const VkClearRect* rect) {
  assert(n==1);++clears;lastClear=*a;lastRects.assign(rect,rect+nr);
}
extern "C" VKAPI_ATTR void VKAPI_CALL vkCmdPipelineBarrier(VkCommandBuffer,VkPipelineStageFlags src,VkPipelineStageFlags dst,VkDependencyFlags,uint32_t count,const VkMemoryBarrier* memory,uint32_t,const VkBufferMemoryBarrier*,uint32_t,const VkImageMemoryBarrier*) {
  assert(src & VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT);
  assert(dst & VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT);
  assert(count==1 && memory[0].srcAccessMask & VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT);
  assert(memory[0].dstAccessMask & VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT);++barriers;
}
namespace plume {
class RenderTexture {};
class RenderTextureView {};
struct VulkanDevice { VkDevice vk{};bool loadStoreOpNoneSupported=true; };
struct VulkanTexture : RenderTexture { RenderTextureDesc desc; VkImageView imageView{}; };
struct VulkanTextureView : RenderTextureView {
  const VulkanTexture* texture; VkImageView vk{}; RenderTextureViewDesc desc;
  VulkanTextureView(const VulkanTexture* t,const RenderTextureViewDesc& d):texture(t),desc(d) {}
};
struct VulkanFramebuffer {
  VulkanDevice* device=nullptr;VkFramebuffer vk{};VkRenderPass renderPass{};VkRenderPass depthClearPasses[4]{};
  std::vector<const VulkanTexture*> colorAttachments;const VulkanTexture* depthAttachment=nullptr;
  std::unique_ptr<VulkanTextureView> depthAttachmentView;bool depthAttachmentReadOnly=false;uint32_t width=0,height=0;
  VulkanFramebuffer(VulkanDevice*,const RenderFramebufferDesc&);~VulkanFramebuffer();
  uint32_t getWidth() const;uint32_t getHeight() const;
};
struct VulkanCommandList {
  VkCommandBuffer vk{}; const VulkanFramebuffer* targetFramebuffer=nullptr;VkRenderPass activeRenderPass{};
  void clearDepthStencil(bool,bool,float,uint32_t,const RenderRect*,uint32_t);
  void checkActiveRenderPass();void endActiveRenderPass();
};
static VkFormat toVk(RenderFormat f) { return f==RenderFormat::D32_FLOAT_S8_UINT?VK_FORMAT_D32_SFLOAT_S8_UINT:VK_FORMAT_R8G8B8A8_UNORM; }
#include "actual-plume-methods.inc"
}
int main() {
  using namespace plume;using namespace eot::nx;
  uint64_t cases=0;
  // Clear behavior: MRT 0..4, aspect masks, several depth values and stencil bytes.
  for(uint32_t colors=0;colors<=4;++colors) {
    VulkanDevice dev; VulkanTexture depth;
    depth.desc=RenderTextureDesc::DepthTarget(1276,720,RenderFormat::D32_FLOAT_S8_UINT);
    depth.desc.flags|=kDepthAttachmentOnly;
    std::array<VulkanTexture,4> color;
    std::array<const RenderTexture*,4> ptr{};
    for(uint32_t i=0;i<colors;++i) {
      color[i].desc=RenderTextureDesc::ColorTarget(1276,720,RenderFormat::R8G8B8A8_UNORM);ptr[i]=&color[i];
    }
    RenderFramebufferDesc desc(ptr.data(),colors,&depth);
    const size_t start=passes.size(), retired=destroyed.size();
    {
      VulkanFramebuffer fb(&dev,desc);
      assert(passes.size()==start+4);
      for(uint32_t mask=1;mask<=3;++mask) {
        const auto& base=passes[start];const auto& clear=passes[start+mask];
        assert(base.attachments.size()==clear.attachments.size());
        for(uint32_t i=0;i<colors;++i)
          assert(clear.attachments[i].loadOp==VK_ATTACHMENT_LOAD_OP_LOAD && clear.attachments[i].storeOp==VK_ATTACHMENT_STORE_OP_STORE);
        auto a=clear.attachments.back();
        assert(a.loadOp==((mask&1)?VK_ATTACHMENT_LOAD_OP_CLEAR:VK_ATTACHMENT_LOAD_OP_LOAD));
        assert(a.stencilLoadOp==((mask&2)?VK_ATTACHMENT_LOAD_OP_CLEAR:VK_ATTACHMENT_LOAD_OP_LOAD));
        assert(a.storeOp==VK_ATTACHMENT_STORE_OP_STORE && a.stencilStoreOp==VK_ATTACHMENT_STORE_OP_STORE);
        assert(a.format==base.attachments.back().format && a.samples==base.attachments.back().samples);
        assert(a.initialLayout==base.attachments.back().initialLayout && a.finalLayout==base.attachments.back().finalLayout);
        assert(clear.deps.size()==base.deps.size());
        for(float z:{0.f,0.25f,0.5f,1.f}) for(uint32_t stencil:{0u,1u,127u,255u}) {
          VulkanCommandList cmd;cmd.targetFramebuffer=&fb;cmd.activeRenderPass=fb.renderPass;
          int b=begins,e=ends,c=clears,bar=barriers;
          cmd.clearDepthStencil(mask&1,mask&2,z,stencil,nullptr,0);
          assert(begins==b+1 && ends==e+1 && clears==c && barriers==bar+1);
          assert(lastPass==fb.depthClearPasses[mask] && cmd.activeRenderPass==lastPass);
          assert(lastValues.size()==colors+1 && lastValues.back().depthStencil.depth==z && lastValues.back().depthStencil.stencil==stencil);
          assert(lastArea.width==1276 && lastArea.height==720);++cases;
        }
      }
      VulkanCommandList cmd;cmd.targetFramebuffer=&fb;
      RenderRect partial(11,17,88,101);int c=clears;
      cmd.clearDepthStencil(true,false,0.125f,0,&partial,1);
      assert(clears==c+1 && lastClear.aspectMask==VK_IMAGE_ASPECT_DEPTH_BIT && lastClear.clearValue.depthStencil.depth==0.125f);
      assert(lastRects.size()==1 && lastRects[0].rect.offset.x==11 && lastRects[0].rect.extent.width==77);++cases;
      // A framebuffer smaller than the depth image must not clear the full image.
      fb.width=100;c=clears;cmd.clearDepthStencil(false,true,0,73,nullptr,0);
      assert(clears==c+1 && lastClear.aspectMask==VK_IMAGE_ASPECT_STENCIL_BIT && lastRects[0].rect.extent.width==100);++cases;
    }
    assert(destroyed.size()==retired+4);++cases;
    // Ineligible/read-only framebuffers don't construct clearing variants.
    for(bool readOnly:{false,true}) {
      depth.desc.flags=RenderTextureFlag::DEPTH_TARGET;desc.depthAttachmentReadOnly=readOnly;
      size_t n=passes.size();VulkanFramebuffer fb(&dev,desc);assert(passes.size()==n+1);++cases;
      if(!readOnly) {
        VulkanCommandList cmd;cmd.targetFramebuffer=&fb;int c=clears;
        cmd.clearDepthStencil(true,true,1.f,193,nullptr,0);
        assert(clears==c+1 && lastPass==fb.renderPass);++cases;
      }
    }
  }
  // Image usage policy: keep every other usage bit and all unmarked textures.
  for(uint32_t usage=0;usage<1024;++usage) {
    assert(TextureUsage(usage,0,VK_IMAGE_USAGE_TRANSFER_DST_BIT)==usage);
    assert(TextureUsage(usage,kDepthAttachmentOnly,VK_IMAGE_USAGE_TRANSFER_DST_BIT)==(usage&~VK_IMAGE_USAGE_TRANSFER_DST_BIT));cases+=2;
  }
  assert(SceneDepthEligible(true,true,1120,632,1,1));++cases;
  for(bool enabled:{false,true}) for(bool depth:{false,true})
    for(uint32_t w:{1120u,1024u,2048u,560u}) for(uint32_t h:{632u,1024u,2048u,316u})
      for(uint32_t s:{1u,2u,4u}) for(uint32_t msaa:{1u,2u,4u}) {
        bool expected=enabled&&depth&&w==1120&&h==632&&s==1&&msaa==1;
        assert(SceneDepthEligible(enabled,depth,w,h,s,msaa)==expected);++cases;
      }
  std::printf("PASS: %llu actual Plume clear/usage policy cases; color/stencil preservation, rect fallback, synchronization, retirement\n", static_cast<unsigned long long>(cases));
}
