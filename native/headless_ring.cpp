// SPDX-License-Identifier: GPL-3.0-or-later
// These overrides are linked ONLY into eot_native_boot, which explicitly clears
// RuntimeConfig.graphics and gpu_plugin. Its guest PM4 ring has no consumer;
// native draw/resolve/present hooks carry out the actual rendering.
#include <rex/hook.h>
#include <rex/ppc/context.h>
REX_HOOK_RAW(eot_D3D_CDevice_BlockOnFence) {}
REX_HOOK_RAW(eot_D3D_CDevice_BlockOnSecondaryPosition) {}
REX_HOOK_RAW(eot_D3D_CDevice_WaitPrimaryRingSpace) {}
REX_HOOK_RAW(D3DDevice_BlockUntilIdle) {}
REX_HOOK_RAW(D3DDevice_IsFencePending) { ctx.r3.u64 = 0; }
