// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
namespace plume {
enum class RenderFormat;
struct RenderPipeline;
}
namespace eot::gpu {
struct VideoState;
plume::RenderPipeline* GetDefaultPresentPipeline(VideoState& state);
#ifdef EOT_DEKO_ULTIMATE
plume::RenderPipeline* GetResolveCopyPipeline(VideoState& state, plume::RenderFormat format);
#endif
}
namespace eot::nx::deko {void ConfigureBackend();void StopRecordWriter();}
namespace eot::nx::deko {void RequestHandheldClock();}
namespace eot::nx::deko {bool QueryTableEnabled();}
#ifdef EOT_DEKO_ULTIMATE
namespace eot::nx::deko {
class ZstdDkshCache;
bool DrawResolvesEnabled();
void NoteDrawResolve();
bool Format10BitEnabled();
bool Srgb8TextureEnabled();
bool PerSlotSpecEnabled();
bool AsyncSpecEnabled();
void SetGlobalZstdCache(ZstdDkshCache* cache);
void NoteLivePerf(double wall_ms, double gpu_ms, double cap_ms, double draw_ms);
struct LivePerfSnapshot { double wall_ms, gpu_ms, cap_ms, draw_ms; };
LivePerfSnapshot GetLivePerf();
}
#endif
