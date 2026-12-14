// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <volk.h>
#include <string>
#include <vector>
namespace eot::nx {
bool PipelineCacheEnabled();
bool PipelinePrewarmEnabled();
VkPipelineCache PipelineCacheFor(VkDevice device,const VkPhysicalDeviceProperties& props);
void PipelineCacheBuilt(VkDevice device,bool success);
void ShutdownPipelineCache(VkDevice device);
std::string ObservedPipelineName();
void QueuePipelineRecords(const std::string& path,const std::string& header,std::vector<std::string>& rows);
}
