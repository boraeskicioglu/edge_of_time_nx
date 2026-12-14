// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <algorithm>
#include <cstdint>
namespace eot::nx {
struct PrewarmBudget {
    std::uint64_t limit_ms=6000;
    bool Continue(std::uint64_t elapsed_ms) const {return !limit_ms || elapsed_ms<limit_ms;}
};
void BeginBootProgress();
bool PrewarmContinue(std::uint32_t completed);
void EndBootProgress();
}
