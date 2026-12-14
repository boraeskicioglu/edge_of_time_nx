// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
namespace eot::nx {
void InitRendererOptions();
bool PreciseImageBarriersEnabled();
std::uint32_t TextureDescriptorCount();
std::uint32_t AnisotropyCap();
float SecondaryCameraScale();
bool PixelSpecializationEnabled();
bool PostprocessSpecializationEnabled();
void NoteTextureDescriptor(std::uint32_t slot);
void NoteImageBarrier(bool precise);
void RendererPresented();
}
