// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <vulkan/vulkan.h>
#include <plume_render_interface_types.h>
namespace eot::nx {
inline constexpr VkAccessFlags kConservativeAccess=VK_ACCESS_MEMORY_READ_BIT|VK_ACCESS_MEMORY_WRITE_BIT;
struct ImageAccess {VkAccessFlags source,destination;bool precise;};
inline VkAccessFlags ImageSourceAccess(plume::RenderTextureLayout layout){
 using L=plume::RenderTextureLayout;
 switch(layout){
 case L::UNKNOWN:case L::SHADER_READ:case L::DEPTH_READ:case L::COPY_SOURCE:case L::RESOLVE_SOURCE:case L::PRESENT:return 0;
 case L::COLOR_WRITE:return VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
 case L::DEPTH_WRITE:return VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
 case L::COPY_DEST:case L::RESOLVE_DEST:return VK_ACCESS_TRANSFER_WRITE_BIT;
 default:return kConservativeAccess;
 }
}
inline VkAccessFlags ImageDestinationAccess(plume::RenderTextureLayout layout){
 using L=plume::RenderTextureLayout;
 switch(layout){
 case L::SHADER_READ:return VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_INPUT_ATTACHMENT_READ_BIT;
 case L::COLOR_WRITE:return VK_ACCESS_COLOR_ATTACHMENT_READ_BIT|VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
 case L::DEPTH_WRITE:return VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT|VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
 case L::DEPTH_READ:return VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT|VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_INPUT_ATTACHMENT_READ_BIT;
 case L::COPY_SOURCE:case L::RESOLVE_SOURCE:return VK_ACCESS_TRANSFER_READ_BIT;
 case L::COPY_DEST:case L::RESOLVE_DEST:return VK_ACCESS_TRANSFER_WRITE_BIT;
 case L::PRESENT:return 0;
 default:return kConservativeAccess;
 }
}
inline bool ImageStagesCover(plume::RenderBarrierStages stages,VkAccessFlags access){
 using namespace plume;
 if(access&kConservativeAccess)return false;
 constexpr auto transfer=VK_ACCESS_TRANSFER_READ_BIT|VK_ACCESS_TRANSFER_WRITE_BIT;
 constexpr auto graphics=VK_ACCESS_COLOR_ATTACHMENT_READ_BIT|VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT|
     VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT|VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT|VK_ACCESS_INPUT_ATTACHMENT_READ_BIT;
 constexpr auto shader=VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_SHADER_WRITE_BIT|VK_ACCESS_UNIFORM_READ_BIT;
 if((access&transfer)&&!(stages&RenderBarrierStage::COPY))return false;
 if((access&graphics)&&!(stages&RenderBarrierStage::GRAPHICS))return false;
 if((access&shader)&&!(stages&RenderBarrierStage::GRAPHICS_AND_COMPUTE))return false;
 return true;
}
inline ImageAccess ImageBarrierAccess(plume::RenderTextureLayout old_layout,plume::RenderTextureLayout new_layout,
                                      plume::RenderBarrierStages old_stages,plume::RenderBarrierStages new_stages,bool enabled){
 const auto source=ImageSourceAccess(old_layout),destination=ImageDestinationAccess(new_layout);
 if(enabled&&ImageStagesCover(old_stages,source)&&ImageStagesCover(new_stages,destination))return {source,destination,true};
 return {kConservativeAccess,kConservativeAccess,false};
}
}
