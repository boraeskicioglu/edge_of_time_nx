// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <volk.h>
#include <array>
#include <string>
namespace eot::nx {
bool GraphicsLibrariesEnabled();
void ConfigureGraphicsLibraries(VkDevice device, bool supported);
void GraphicsLibrariesBeginGameplay();
void ResetGraphicsLibraries(VkDevice device);
void ShutdownGraphicsLibraries(VkDevice device);
void ReportGraphicsLibraries();
// Only the pinned Plume single-subpass render-pass builder calls this interface.
// Returns false for any state not explicitly serialized; caller uses the full PSO.
bool GraphicsLibraryKeys(const VkGraphicsPipelineCreateInfo& info,
    const VkFormat* colors, unsigned count, VkFormat depth, std::array<std::string,4>& keys);
VkResult CreateGraphicsPipeline(VkDevice device, VkPipelineCache cache,
    const VkGraphicsPipelineCreateInfo& info, const VkFormat* colors,
    unsigned count, VkFormat depth, VkPipeline* pipeline);
}
