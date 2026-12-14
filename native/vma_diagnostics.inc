namespace eot::nx {
void LogGpuMemory(plume::RenderDevice* device, const char* reason) {
  if (!device) return;
  auto* vulkan = static_cast<plume::VulkanDevice*>(device);
  if (!vulkan->allocator) return;
  const VkPhysicalDeviceMemoryProperties* properties = nullptr;
  vmaGetMemoryProperties(vulkan->allocator, &properties);
  if (!properties) return;
  VmaBudget heaps[VK_MAX_MEMORY_HEAPS]{};
  vmaGetHeapBudgets(vulkan->allocator, heaps);
  constexpr double MiB = 1024.0 * 1024.0;
  for (uint32_t i = 0; i < properties->memoryHeapCount; ++i) {
    const auto& heap = heaps[i];
    EOT_INFO("[nx_memory] {} heap={} allocations={} allocated={:.1f} MiB blocks={} reserved={:.1f} MiB usage={:.1f} budget={:.1f} MiB",
      reason, i, heap.statistics.allocationCount, heap.statistics.allocationBytes / MiB,
      heap.statistics.blockCount, heap.statistics.blockBytes / MiB, heap.usage / MiB, heap.budget / MiB);
  }
}
}