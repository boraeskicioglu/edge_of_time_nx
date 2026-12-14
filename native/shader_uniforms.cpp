// SPDX-License-Identifier: GPL-3.0-or-later
#include "shader_uniforms.h"
#include "gpu/device.h"
#include "gpu/render_thread.h"
#include "core/logging.h"
#include <plume_vulkan.h>
#include <rex/cvar.h>
#include <array>
#include <limits>
#include <map>
#include <vector>
REXCVAR_DEFINE_BOOL(eot_switch_shader_ubo, true, "EdgeOfTime/Switch",
                   "Uniform constant reads for profiled vertex and pixel shaders")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
namespace eot::nx {
namespace {
constexpr std::uint32_t kSetsPerPool = 256;
constexpr VkDeviceSize kVertexBytes = 256 * 16, kPixelBytes = 224 * 16, kSharedBytes = 59 * 16;
static_assert(sizeof(eot::gpu::SharedConstants) == kSharedBytes);
using Key = std::array<std::uintptr_t, 3>;
struct Slot {
    std::vector<VkDescriptorPool> pools;
    std::map<Key, VkDescriptorSet> sets;
    std::uint32_t allocated = 0;
};
struct UniformState {
    VkDevice device = VK_NULL_HANDLE;
    VkDescriptorSetLayout layout = VK_NULL_HANDLE;
    std::array<Slot, eot::gpu::kNumFrames> slots;
    VkDescriptorSet bound = VK_NULL_HANDLE;
    std::array<std::uint32_t, 3> offsets{};
} uniforms;
// Fixed descriptor ranges require complete allocations, aligned dynamic offsets,
// and buffer usage declaring UNIFORM_BUFFER. Never update an in-flight set.
bool Valid(const eot::gpu::UploadAlloc &a, VkDeviceSize bytes) {
    if (!a.buffer || a.size < bytes || a.offset % 256 ||
        a.offset > std::numeric_limits<std::uint32_t>::max()) return false;
    const auto *b = static_cast<const plume::VulkanBuffer *>(a.buffer);
    return (b->desc.flags & plume::RenderBufferFlag::CONSTANT) != 0 && b->vk &&
           a.offset <= b->desc.size && bytes <= b->desc.size - a.offset;
}
VkDescriptorSet GetSet(eot::gpu::VideoState &s, const eot::gpu::UploadAlloc &vertex,
                       const eot::gpu::UploadAlloc &pixel,
                       const eot::gpu::UploadAlloc &shared) {
    auto &slot = uniforms.slots[s.recording_slot()];
    const Key key{reinterpret_cast<std::uintptr_t>(vertex.buffer),
                  reinterpret_cast<std::uintptr_t>(pixel.buffer),
                  reinterpret_cast<std::uintptr_t>(shared.buffer)};
    if (auto it = slot.sets.find(key); it != slot.sets.end()) return it->second;
    const auto poolIndex = slot.allocated / kSetsPerPool;
    if (poolIndex == slot.pools.size()) {
        VkDescriptorPoolSize size{VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, kSetsPerPool * 3};
        VkDescriptorPoolCreateInfo info{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
        info.maxSets = kSetsPerPool; info.poolSizeCount = 1; info.pPoolSizes = &size;
        VkDescriptorPool pool = VK_NULL_HANDLE;
        if (vkCreateDescriptorPool(uniforms.device, &info, nullptr, &pool) != VK_SUCCESS)
            return VK_NULL_HANDLE;
        slot.pools.push_back(pool);
    }
    VkDescriptorSetAllocateInfo allocate{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    allocate.descriptorPool = slot.pools[poolIndex]; allocate.descriptorSetCount = 1;
    allocate.pSetLayouts = &uniforms.layout;
    VkDescriptorSet set = VK_NULL_HANDLE;
    if (vkAllocateDescriptorSets(uniforms.device, &allocate, &set) != VK_SUCCESS)
        return VK_NULL_HANDLE;
    const auto *v = static_cast<const plume::VulkanBuffer *>(vertex.buffer);
    const auto *p = static_cast<const plume::VulkanBuffer *>(pixel.buffer);
    const auto *h = static_cast<const plume::VulkanBuffer *>(shared.buffer);
    VkDescriptorBufferInfo buffers[3]{{v->vk, 0, kVertexBytes}, {p->vk, 0, kPixelBytes}, {h->vk, 0, kSharedBytes}};
    VkWriteDescriptorSet writes[3]{};
    for (std::uint32_t i = 0; i < 3; ++i) {
        writes[i].sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        writes[i].dstSet = set; writes[i].dstBinding = i;
        writes[i].descriptorCount = 1;
        writes[i].descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC;
        writes[i].pBufferInfo = &buffers[i];
    }
    vkUpdateDescriptorSets(uniforms.device, 3, writes, 0, nullptr);
    ++slot.allocated; slot.sets.emplace(key, set);
    return set;
}
}
bool ShaderUniformEnabled() { return REXCVAR_GET(eot_switch_shader_ubo); }
bool ShaderUniformInit(eot::gpu::VideoState &s) {
    auto *device = static_cast<plume::VulkanDevice *>(s.device.get());
    auto *pipeline = static_cast<plume::VulkanPipelineLayout *>(s.pipeline_layout.get());
    const auto &limits = device->physicalDeviceProperties.limits;
    if (uniforms.device || pipeline->descriptorSetLayouts.size() != 5 ||
        limits.minUniformBufferOffsetAlignment > 256 ||
        (limits.minUniformBufferOffsetAlignment && 256 % limits.minUniformBufferOffsetAlignment) ||
        limits.maxUniformBufferRange < kVertexBytes || limits.maxBoundDescriptorSets < 6 ||
        limits.maxDescriptorSetUniformBuffersDynamic < 3) {
        EOT_ERROR("[nx_shader_ubo] incompatible device limits/layout"); return false;
    }
    VkDescriptorSetLayoutBinding bindings[3]{};
    for (std::uint32_t i = 0; i < 3; ++i) {
        bindings[i].binding = i; bindings[i].descriptorCount = 1;
        bindings[i].descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC;
        bindings[i].stageFlags = i == 0 ? VK_SHADER_STAGE_VERTEX_BIT :
            i == 1 ? VK_SHADER_STAGE_FRAGMENT_BIT : VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT;
    }
    VkDescriptorSetLayoutCreateInfo info{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    info.bindingCount = 3; info.pBindings = bindings;
    VkDescriptorSetLayout extra = VK_NULL_HANDLE;
    if (vkCreateDescriptorSetLayout(device->vk, &info, nullptr, &extra) != VK_SUCCESS) return false;
    VkDescriptorSetLayout sets[6]{};
    for (std::uint32_t i = 0; i < 5; ++i) sets[i] = pipeline->descriptorSetLayouts[i]->vk;
    sets[5] = extra;
    VkPipelineLayoutCreateInfo layout{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    layout.setLayoutCount = 6; layout.pSetLayouts = sets;
    layout.pushConstantRangeCount = static_cast<std::uint32_t>(pipeline->pushConstantRanges.size());
    layout.pPushConstantRanges = pipeline->pushConstantRanges.data();
    VkPipelineLayout replacement = VK_NULL_HANDLE;
    if (vkCreatePipelineLayout(device->vk, &layout, nullptr, &replacement) != VK_SUCCESS) {
        vkDestroyDescriptorSetLayout(device->vk, extra, nullptr); return false;
    }
    // Called before helper/game pipelines exist. Plume continues to own sets 0..4.
    vkDestroyPipelineLayout(device->vk, pipeline->vk, nullptr);
    pipeline->vk = replacement; uniforms.device = device->vk; uniforms.layout = extra;
    EOT_INFO("[nx_shader_ubo] enabled={} vertices=17 pixels=14 set=5 bindings=0,1,2 ranges=4096,3584,944 alignment=256",
             ShaderUniformEnabled());
    return true;
}
bool ShaderUniformBind(eot::gpu::VideoState &s, const eot::gpu::UploadAlloc &vertex,
                       const eot::gpu::UploadAlloc &pixel,
                       const eot::gpu::UploadAlloc &shared) {
    if (!uniforms.device || !Valid(vertex, kVertexBytes) || !Valid(pixel, kPixelBytes) || !Valid(shared, kSharedBytes)) {
        EOT_ERROR("[nx_shader_ubo] invalid constant allocation"); return false;
    }
    auto set = GetSet(s, vertex, pixel, shared);
    if (!set) { EOT_ERROR("[nx_shader_ubo] descriptor allocation failed"); return false; }
    std::array<std::uint32_t, 3> offsets{static_cast<std::uint32_t>(vertex.offset),
                                        static_cast<std::uint32_t>(pixel.offset),
                                        static_cast<std::uint32_t>(shared.offset)};
    if (uniforms.bound == set && uniforms.offsets == offsets) return true;
    auto *cmd = static_cast<plume::VulkanCommandList *>(s.command_list);
    auto *layout = static_cast<plume::VulkanPipelineLayout *>(s.pipeline_layout.get());
    vkCmdBindDescriptorSets(cmd->vk, VK_PIPELINE_BIND_POINT_GRAPHICS, layout->vk, 5, 1,
                            &set, 3, offsets.data());
    uniforms.bound = set; uniforms.offsets = offsets;
    return true;
}
void ShaderUniformBeginCommandList() { uniforms.bound = VK_NULL_HANDLE; }
void ShaderUniformResetFrame(std::uint32_t slot) {
    // Caller has waited for this slot's GPU fence, before upload chunks can be freed.
    if (!uniforms.device || slot >= uniforms.slots.size()) return;
    auto &frame = uniforms.slots[slot];
    frame.sets.clear(); frame.allocated = 0;
    for (auto pool : frame.pools) {
        const auto result = vkResetDescriptorPool(uniforms.device, pool, 0);
        if (result != VK_SUCCESS) EOT_ERROR("[nx_shader_ubo] pool reset failed {}", int(result));
    }
    ShaderUniformBeginCommandList();
}
void ShaderUniformShutdown() {
    if (!uniforms.device) return;
    for (auto &slot : uniforms.slots)
        for (auto pool : slot.pools) vkDestroyDescriptorPool(uniforms.device, pool, nullptr);
    vkDestroyDescriptorSetLayout(uniforms.device, uniforms.layout, nullptr);
    uniforms = {};
}
}
