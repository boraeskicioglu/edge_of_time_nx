// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
namespace eot::gpu { struct VideoState; struct UploadAlloc; }
namespace eot::nx {
inline constexpr std::uint32_t kShaderUniformSpec = 1u << 8;
bool ShaderUniformEnabled();
bool ShaderUniformInit(eot::gpu::VideoState &s);
bool ShaderUniformBind(eot::gpu::VideoState &s, const eot::gpu::UploadAlloc &vertex,
                       const eot::gpu::UploadAlloc &pixel,
                       const eot::gpu::UploadAlloc &shared);
void ShaderUniformBeginCommandList();
void ShaderUniformResetFrame(std::uint32_t slot);
void ShaderUniformShutdown();
}
