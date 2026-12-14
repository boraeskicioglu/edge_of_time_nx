// SPDX-License-Identifier: GPL-3.0-or-later
#include "fps_overlay.h"
#include "fps_meter.h"
#include "renderer_options.h"
#include <plume_render_interface.h>
#include <atomic>
#include <rex/cvar.h>
REXCVAR_DEFINE_BOOL(eot_switch_fps_counter, false, "EdgeOfTime/Switch", "Live presented-frame FPS in the top-left corner");
namespace eot::nx {
namespace{FpsMeter meter;HudGeometry cached;std::uint32_t cached_width=0,cached_height=0;int cached_tenths=-2;std::atomic<int> g_live_tenths{-1};}
int LiveFpsTenths(){return g_live_tenths.load(std::memory_order_relaxed);}
void FpsPresented(std::uint64_t tick,double tick_ms,bool success){
 meter.Presented(tick,tick_ms,success);
 g_live_tenths.store(meter.Tenths(tick,tick_ms),std::memory_order_relaxed);
 if(success)RendererPresented();
}
void DrawFpsOverlay(plume::RenderCommandList* cmd,std::uint32_t width,std::uint32_t height,std::uint64_t tick,double tick_ms){
 if(!REXCVAR_GET(eot_switch_fps_counter)||!cmd||width<=12||height<=12)return;
 const int tenths=meter.Tenths(tick,tick_ms);
 if(tenths!=cached_tenths||width!=cached_width||height!=cached_height){cached=BuildFpsHud(width,height,tenths);cached_tenths=tenths;cached_width=width;cached_height=height;}
 const auto& b=cached.background;plume::RenderRect background(b.left,b.top,b.right,b.bottom);
 cmd->clearColor(0,plume::RenderColor(0,0,0,1),&background,1);
 std::array<plume::RenderRect,168> ink;
 for(std::uint32_t i=0;i<cached.count;++i){const auto& r=cached.ink[i];ink[i]=plume::RenderRect(r.left,r.top,r.right,r.bottom);}
 if(cached.count)cmd->clearColor(0,plume::RenderColor(1,1,1,1),ink.data(),cached.count);
}
}
