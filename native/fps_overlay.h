// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
namespace plume{struct RenderCommandList;}
namespace eot::nx{
void DrawFpsOverlay(plume::RenderCommandList*,std::uint32_t,std::uint32_t,std::uint64_t,double);
void FpsPresented(std::uint64_t,double,bool);
int LiveFpsTenths();
}
