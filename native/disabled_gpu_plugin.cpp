// SPDX-License-Identifier: GPL-3.0-or-later
#include <rex/system/gpu_plugin.h>
#include "core/logging.h"

// The Switch SDK whole-archives its loader, including these static ABI calls.
// Native boot never requests an emulation plugin. Fail closed if that changes.
extern "C" uint32_t rex_gpu_abi_version(void) {
  return rex::system::kGpuPluginAbiVersion;
}
extern "C" rex::system::IGraphicsSystem* rex_gpu_create(
    uint32_t, const rex::system::GpuCreateInfo*) {
  EOT_CRITICAL("GPU emulation plugin requested in native-only boot; refusing to create it");
  return nullptr;
}
