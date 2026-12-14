"""Checked, reversible addition to the existing Plume cache adapter.
Keep all state static; reuse four compiled parts including specialization data.
"""
from prepare_shader_uniforms import edit

def replacements():
 return [
 ('#include "pipeline_cache.h"','#include "pipeline_cache.h"\n#include "graphics_libraries.h"'),
 ('        VK_EXT_DESCRIPTOR_INDEXING_EXTENSION_NAME,','        VK_EXT_GRAPHICS_PIPELINE_LIBRARY_EXTENSION_NAME,\n        VK_EXT_DESCRIPTOR_INDEXING_EXTENSION_NAME,'),
 ('        VkPhysicalDeviceFeatures2 deviceFeatures = {};', '''        VkPhysicalDeviceGraphicsPipelineLibraryFeaturesEXT libraryFeatures = {};
        const bool libraryFound = supportedOptionalExtensions.count(VK_EXT_GRAPHICS_PIPELINE_LIBRARY_EXTENSION_NAME) &&
            supportedOptionalExtensions.count(VK_KHR_PIPELINE_LIBRARY_EXTENSION_NAME);
        if (libraryFound) {
            libraryFeatures.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_GRAPHICS_PIPELINE_LIBRARY_FEATURES_EXT;
            libraryFeatures.pNext = featuresChain;
            featuresChain = &libraryFeatures;
        }

        VkPhysicalDeviceFeatures2 deviceFeatures = {};'''),
 ('        // Build the device creation chain.', '''        VkPhysicalDeviceGraphicsPipelineLibraryPropertiesEXT libraryProperties = {};
        if (libraryFeatures.graphicsPipelineLibrary) {
            libraryProperties.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_GRAPHICS_PIPELINE_LIBRARY_PROPERTIES_EXT;
            VkPhysicalDeviceProperties2 properties = {};
            properties.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
            properties.pNext = &libraryProperties;
            vkGetPhysicalDeviceProperties2(physicalDevice, &properties);
        }
        const bool librariesSupported = libraryFeatures.graphicsPipelineLibrary &&
            libraryProperties.graphicsPipelineLibraryFastLinking;

        // Build the device creation chain.'''),
 ('        void *createDeviceChain = nullptr;', '''        void *createDeviceChain = nullptr;
        if (librariesSupported) {
            libraryFeatures.pNext = createDeviceChain;
            createDeviceChain = &libraryFeatures;
        }'''),
 ('        for (uint32_t i = 0; i < queueFamilyCount; i++) {\n            for (uint32_t j = 0; j < queueFamilies[i].queues.size(); j++) {', '''        eot::nx::ConfigureGraphicsLibraries(vk, librariesSupported);
        for (uint32_t i = 0; i < queueFamilyCount; i++) {
            for (uint32_t j = 0; j < queueFamilies[i].queues.size(); j++) {'''),
 ('vkCreateGraphicsPipelines(device->vk, eot::nx::PipelineCacheFor(device->vk, device->physicalDeviceProperties), 1, &pipelineInfo, nullptr, &vk);',
  'eot::nx::CreateGraphicsPipeline(device->vk, eot::nx::PipelineCacheFor(device->vk, device->physicalDeviceProperties), pipelineInfo, renderTargetFormats.data(), desc.renderTargetCount, toVk(desc.depthTargetFormat), &vk);'),
 ('    VulkanShader::~VulkanShader() {','    VulkanShader::~VulkanShader() {\n        eot::nx::ResetGraphicsLibraries(device->vk);'),
 ('    VulkanPipelineLayout::~VulkanPipelineLayout() {','    VulkanPipelineLayout::~VulkanPipelineLayout() {\n        eot::nx::ResetGraphicsLibraries(device->vk);'),
 ('            eot::nx::ShutdownPipelineCache(vk);','            eot::nx::ShutdownGraphicsLibraries(vk);\n            eot::nx::ShutdownPipelineCache(vk);')]

def adapt_libraries(s):
 for a,b in replacements():s=edit(s,a,b)
 return s

def restore_libraries(s):
 for a,b in reversed(replacements()):s=edit(s,b,a)
 return s
