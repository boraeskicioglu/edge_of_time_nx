// Execute the actual linked Plume image/buffer barrier recording body.
#include <vulkan/vulkan.h>
#include <plume_render_interface_types.h>
#include "renderer_barrier_policy.h"
#include <array>
#include <vector>
#include <cstdio>
#include <cassert>
static bool enable=false;static unsigned ended=0,precise=0,recorded=0;
namespace eot::nx{bool PreciseImageBarriersEnabled(){return enable;}void NoteImageBarrier(bool p){if(p)++precise;}}
struct Emission{VkPipelineStageFlags source,destination;std::vector<VkBufferMemoryBarrier> buffers;std::vector<VkImageMemoryBarrier> images;};
static std::vector<Emission> emits;
extern "C" VKAPI_ATTR void VKAPI_CALL vkCmdPipelineBarrier(VkCommandBuffer,VkPipelineStageFlags s,VkPipelineStageFlags d,VkDependencyFlags flags,
 uint32_t memoryCount,const VkMemoryBarrier*,uint32_t bc,const VkBufferMemoryBarrier* b,uint32_t ic,const VkImageMemoryBarrier* i){
 assert(flags==0&&memoryCount==0);Emission e{s,d};if(bc)e.buffers.assign(b,b+bc);if(ic)e.images.assign(i,i+ic);emits.push_back(e);++recorded;
}
namespace plume {
struct RenderBuffer{};struct RenderTexture{};
struct VulkanBuffer:RenderBuffer{VkBuffer vk{};struct{uint64_t size=65536;}desc;RenderBarrierStages barrierStages=0;};
struct VulkanTexture:RenderTexture{VkImage vk{};struct{uint32_t mipLevels=3,arraySize=2;RenderFormat format=RenderFormat::R8G8B8A8_UNORM;RenderTextureFlags flags=0;}desc;
 RenderTextureLayout textureLayout=RenderTextureLayout::UNKNOWN;RenderBarrierStages barrierStages=0;};
struct MockDevice{struct{bool geometryShader=false,raytracing=false;}capabilities;};
struct MockQueue{MockDevice*device;};
struct VulkanCommandList{MockQueue*queue;VkCommandBuffer vk{};void endActiveRenderPass(){++ended;}
 void barriers(RenderBarrierStages,const RenderBufferBarrier*,uint32_t,const RenderTextureBarrier*,uint32_t);};
static VkImageAspectFlags toAspectFlags(RenderFormat,RenderTextureFlags){return VK_IMAGE_ASPECT_COLOR_BIT;}
#include "actual-renderer-barriers.inc"
}
// Independent access requirements, expressed through Vulkan stage bits.
bool supported(VkPipelineStageFlags stages,VkAccessFlags access){
 if(access&(VK_ACCESS_MEMORY_READ_BIT|VK_ACCESS_MEMORY_WRITE_BIT))return false;
 if((access&(VK_ACCESS_TRANSFER_READ_BIT|VK_ACCESS_TRANSFER_WRITE_BIT))&&!(stages&VK_PIPELINE_STAGE_TRANSFER_BIT))return false;
 if((access&(VK_ACCESS_COLOR_ATTACHMENT_READ_BIT|VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT))&&!(stages&VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT))return false;
 if((access&(VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT|VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT))&&!(stages&(VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT|VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT)))return false;
 if((access&VK_ACCESS_INPUT_ATTACHMENT_READ_BIT)&&!(stages&VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT))return false;
 if((access&(VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_SHADER_WRITE_BIT))&&!(stages&(VK_PIPELINE_STAGE_VERTEX_SHADER_BIT|VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT|VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT)))return false;
 return true;
}
int main(){using namespace plume;using namespace eot::nx;unsigned cases=0;
 constexpr VkAccessFlags source[11]{0,kConservativeAccess,0,VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT,VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT,0,0,VK_ACCESS_TRANSFER_WRITE_BIT,0,VK_ACCESS_TRANSFER_WRITE_BIT,0};
 constexpr VkAccessFlags dest[11]{kConservativeAccess,kConservativeAccess,VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_INPUT_ATTACHMENT_READ_BIT,
 VK_ACCESS_COLOR_ATTACHMENT_READ_BIT|VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT,VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT|VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT,
 VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT|VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_INPUT_ATTACHMENT_READ_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_ACCESS_TRANSFER_WRITE_BIT,
 VK_ACCESS_TRANSFER_READ_BIT,VK_ACCESS_TRANSFER_WRITE_BIT,0};
 MockDevice device;MockQueue queue{&device};VulkanCommandList cmd{&queue};
 for(unsigned caps=0;caps<4;++caps){device.capabilities.geometryShader=caps&1;device.capabilities.raytracing=caps&2;
 for(unsigned old=0;old<11;++old)for(unsigned next=0;next<11;++next)for(unsigned src=0;src<8;++src)for(unsigned dst=0;dst<8;++dst){
  VulkanTexture image;image.vk=reinterpret_cast<VkImage>(42);VulkanBuffer buffer;buffer.vk=reinterpret_cast<VkBuffer>(43);
  RenderTextureBarrier ib(&image,RenderTextureLayout(next));RenderBufferBarrier bb(&buffer,RenderBufferAccess::READ);
  emits.clear();
  for(unsigned mode=0;mode<2;++mode){enable=mode;image.textureLayout=RenderTextureLayout(old);image.barrierStages=src;buffer.barrierStages=src;
   cmd.barriers(dst,&bb,1,&ib,1);assert(image.textureLayout==RenderTextureLayout(next)&&image.barrierStages==dst&&buffer.barrierStages==dst);
  }
  assert(emits.size()==2);const auto& control=emits[0];const auto& optimized=emits[1];
  assert(control.source==optimized.source&&control.destination==optimized.destination);
  assert(control.source==(VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT|toStageFlags(src,caps&1,caps&2)));
  assert(control.destination==(VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT|toStageFlags(dst,caps&1,caps&2)));
  const bool exact=supported(control.source,source[old])&&supported(control.destination,dest[next]);
  for(const auto& e:emits){assert(e.buffers.size()==1&&e.images.size()==1);
   assert(e.buffers[0].srcAccessMask==kConservativeAccess&&e.buffers[0].dstAccessMask==kConservativeAccess&&e.buffers[0].size==65536&&e.buffers[0].offset==0);
   assert(e.images[0].oldLayout==toImageLayout(RenderTextureLayout(old))&&e.images[0].newLayout==toImageLayout(RenderTextureLayout(next)));
   assert(e.images[0].subresourceRange.levelCount==3&&e.images[0].subresourceRange.layerCount==2&&e.images[0].subresourceRange.aspectMask==VK_IMAGE_ASPECT_COLOR_BIT);
   assert(e.images[0].image==image.vk&&e.images[0].srcQueueFamilyIndex==VK_QUEUE_FAMILY_IGNORED&&e.images[0].dstQueueFamilyIndex==VK_QUEUE_FAMILY_IGNORED);
  }
  assert(control.images[0].srcAccessMask==kConservativeAccess&&control.images[0].dstAccessMask==kConservativeAccess);
  assert(optimized.images[0].srcAccessMask==(exact?source[old]:kConservativeAccess)&&optimized.images[0].dstAccessMask==(exact?dest[next]:kConservativeAccess));++cases;
 }}
 auto before=ended;cmd.barriers(0,nullptr,0,nullptr,0);assert(ended==before);++cases;
 assert(precise>0&&recorded==61952);
 std::printf("PASS: %u actual Plume barrier cases; 61952 emissions, unchanged stages/buffers/ranges/layouts and guarded image accesses\n",cases);
}
