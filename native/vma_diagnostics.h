// Shared SDK VMA diagnostics; render thread periodic / throttled failure callers.
#pragma once
namespace plume { struct RenderDevice; }
namespace eot::nx { void LogGpuMemory(plume::RenderDevice* device, const char* reason); }