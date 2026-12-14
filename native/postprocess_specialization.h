// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
#include <vector>
namespace eot::nx {
inline constexpr std::uint64_t kPostprocessShader = 0x9613feebc54f4ee4ull;
// The original shader reads pixel booleans 128..140 from shared byte 336.
// Keep every choice; encode those exact 13 bits in an existing PSO key word.
inline constexpr std::uint32_t kPostprocessFlags = 0x1fffu;
inline constexpr std::uint32_t kPostprocessEnable = 1u << 15;
inline constexpr std::uint32_t kPostprocessSpecMask = (kPostprocessFlags << 16) | kPostprocessEnable;
constexpr std::uint32_t PostprocessSpec(std::uint64_t hash, std::uint32_t booleans, bool enabled) {
    return enabled && hash == kPostprocessShader
        ? kPostprocessEnable | ((booleans & kPostprocessFlags) << 16) : 0;
}
constexpr std::uint32_t PostprocessMask(std::uint64_t hash, bool enabled) {
    return enabled && hash == kPostprocessShader ? kPostprocessSpecMask : 0;
}
bool SpecializePostprocess(std::vector<std::uint8_t>& bytes);
bool PreparePostprocessShader(std::vector<std::uint8_t>& bytes, bool pixel,
                              std::uint64_t hash, bool enabled);
struct PostprocessCounters { std::uint64_t modules, sites, selections; std::uint32_t last_flags; };
PostprocessCounters PostprocessStatistics();
void NotePostprocessSelection(std::uint32_t spec);
}
