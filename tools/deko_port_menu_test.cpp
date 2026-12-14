// SPDX-License-Identifier: GPL-3.0-or-later
// Host unit test for Port Menu controller filter state machine, atomic TOML writer,
// and zero-allocation render-thread stable sort parity vs std::stable_sort.
#include "port_menu_core.h"

#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <random>
#include <sstream>
#include <string>
#include <vector>

using namespace eot::nx::deko;

namespace {
// Mirrors the exact zero-alloc static-scratch stable sort emitted into render_thread.cpp.
void ZeroAllocStableSort(uint32_t* sort_order, const uint64_t* sort_keys, uint32_t run) {
  if (run <= 24) {
    for (uint32_t i = 1; i < run; ++i) {
      const uint32_t idx = sort_order[i];
      const uint64_t k = sort_keys[idx];
      uint32_t j = i;
      while (j > 0 && sort_keys[sort_order[j - 1]] > k) {
        sort_order[j] = sort_order[j - 1];
        --j;
      }
      sort_order[j] = idx;
    }
  } else {
    static uint32_t sort_tmp[512];
    uint32_t* src = sort_order;
    uint32_t* dst = sort_tmp;
    for (uint32_t width = 1; width < run; width <<= 1) {
      for (uint32_t left = 0; left < run; left += width << 1) {
        const uint32_t mid = std::min(left + width, run);
        const uint32_t right = std::min(left + (width << 1), run);
        uint32_t a = left, b = mid, out = left;
        while (a < mid && b < right)
          dst[out++] = (sort_keys[src[a]] <= sort_keys[src[b]]) ? src[a++] : src[b++];
        while (a < mid) dst[out++] = src[a++];
        while (b < right) dst[out++] = src[b++];
      }
      std::swap(src, dst);
    }
    if (src != sort_order) std::memcpy(sort_order, src, run * sizeof(uint32_t));
  }
}
}  // namespace

int main(int argc, char** argv) {
  const std::filesystem::path tmp_toml =
      (argc >= 2) ? std::filesystem::path(argv[1])
                  : (std::filesystem::temp_directory_path() / "eot_port_menu_test.toml");

  // 1. Test default L + R + Minus state machine (default mode = kLRMinus)
  {
    PortMenuFilterState f;
    assert(f.combo.load() == static_cast<int>(PortMenuCombo::kLRMinus));
    uint16_t inj = 0;
    // Plain Minus passes straight through to the game (Upgrades/Back)!
    assert(f.FilterButtons(kPadBtnMinus, &inj) == kPadBtnMinus && !f.open.load());
    assert(f.FilterButtons(kPadBtnL | kPadBtnMinus, &inj) == (kPadBtnL | kPadBtnMinus) && !f.open.load());
    // All 3 held -> opens menu and blocks game input
    assert(f.FilterButtons(kPadBtnL | kPadBtnR | kPadBtnMinus, &inj) == 0 && f.open.load());
    assert(f.FilterButtons(0, &inj) == 0 && f.open.load());
    // All 3 held again -> closes menu, keeps L/R/Minus swallowed until release
    assert(f.FilterButtons(kPadBtnL | kPadBtnR | kPadBtnMinus, &inj) == 0 && !f.open.load());
    assert(f.FilterButtons(kPadBtnMinus, &inj) == 0 && !f.open.load());
    assert(f.FilterButtons(0, &inj) == 0 && !f.open.load());
    assert(f.FilterButtons(kPadBtnMinus, &inj) == kPadBtnMinus && !f.open.load());
  }

  // 2. Test Minus-only mode + SendBack injection
  {
    PortMenuFilterState f;
    f.combo.store(static_cast<int>(PortMenuCombo::kMinus));
    uint16_t inj = 0;
    assert(f.FilterButtons(kPadBtnL, &inj) == kPadBtnL && inj == 0 && !f.open.load());
    assert(f.FilterButtons(kPadBtnMinus, &inj) == 0 && f.open.load() && inj == 0);
    assert(f.FilterButtons(kPadBtnMinus, &inj) == 0 && f.open.load());
    assert(f.FilterButtons(0, &inj) == 0 && f.open.load());
    assert(f.FilterButtons(kPadBtnMinus, &inj) == 0 && !f.open.load());
    assert(f.FilterButtons(kPadBtnMinus, &inj) == 0 && !f.open.load());
    assert(f.FilterButtons(0, &inj) == 0 && !f.open.load());
    // SendBack injects kXInputBack for requested poll count
    f.RequestOpen(true);
    f.RequestSendBack(3);
    assert(!f.open.load());
    for (int i = 0; i < 3; ++i) {
      assert(f.FilterButtons(0, &inj) == 0 && inj == kXInputBack);
    }
    assert(f.FilterButtons(0, &inj) == 0 && inj == 0);
  }

  // 3. Test comment-preserving atomic TOML updater
  {
    std::remove(tmp_toml.string().c_str());
    const std::string seed =
        "# Edge of Time NX config\n"
        "log_level = \"info\"\n"
        "eot_resolution = \"720p\"\n"
        "eot_fps_limit = 30\n"
        "eot_deko_tiled_cache = false\n"
        "\n"
        "[input_p1]\n"
        "a = \"B\"\n";
    {
      std::ofstream out(tmp_toml, std::ios::binary);
      out << seed;
    }
    const std::vector<TomlEntry> edits = {
        {"eot_resolution", "\"540p\""},
        {"eot_fps_limit", "60"},
        {"eot_deko_tiled_cache", "true"},
        {"eot_bloom", "false"},
        {"eot_port_menu_combo", "\"lr_minus\""},
        {"audio_xma_kick_wake_idle_only", "true"},
        {"kernel_handle_lookup_striped", "true"},
        {"kernel_critsec_direct_futex", "true"},
        {"masseffect_io_window_kb", "1024"},
    };
    std::string err;
    if (!SaveTomlFileAtomic(tmp_toml, edits, err)) {
      std::cerr << "SaveTomlFileAtomic failed: " << err << "\n";
      return 1;
    }
    std::ifstream in(tmp_toml, std::ios::binary);
    std::ostringstream ss;
    ss << in.rdbuf();
    const std::string got = ss.str();
    assert(got.find("# Edge of Time NX config\n") != std::string::npos);
    assert(got.find("log_level = \"info\"\n") != std::string::npos);
    assert(got.find("eot_resolution = \"540p\"\n") != std::string::npos);
    assert(got.find("eot_fps_limit = 60\n") != std::string::npos);
    assert(got.find("eot_deko_tiled_cache = true\n") != std::string::npos);
    assert(got.find("eot_bloom = false\n") != std::string::npos);
    assert(got.find("eot_port_menu_combo = \"lr_minus\"\n") != std::string::npos);
    assert(got.find("audio_xma_kick_wake_idle_only = true\n") != std::string::npos);
    assert(got.find("kernel_handle_lookup_striped = true\n") != std::string::npos);
    assert(got.find("kernel_critsec_direct_futex = true\n") != std::string::npos);
    assert(got.find("masseffect_io_window_kb = 1024\n") != std::string::npos);
    assert(got.find("eot_bloom = false") < got.find("[input_p1]"));
    assert(got.find("[input_p1]\na = \"B\"\n") != std::string::npos);
  }

  // 4. Test zero-alloc stable sort matches std::stable_sort identically across 2..512 runs
  {
    std::mt19937_64 rng(0xE075047ULL);
    uint64_t keys[512];
    uint32_t ours[512], ref[512];
    for (uint32_t run : {2u, 3u, 7u, 16u, 23u, 24u, 25u, 31u, 32u, 33u, 64u, 100u, 255u, 256u, 333u, 512u}) {
      for (int pattern = 0; pattern < 4; ++pattern) {
        for (uint32_t i = 0; i < run; ++i) {
          if (pattern == 0) keys[i] = rng() % 8;       // heavy duplicates (shader sort keys!)
          else if (pattern == 1) keys[i] = rng();      // full 64-bit random
          else if (pattern == 2) keys[i] = run - i;    // reverse sorted
          else keys[i] = i / 3;                        // already sorted with ties
          ours[i] = i;
          ref[i] = i;
        }
        ZeroAllocStableSort(ours, keys, run);
        std::stable_sort(ref, ref + run, [&](uint32_t a, uint32_t b) { return keys[a] < keys[b]; });
        for (uint32_t i = 0; i < run; ++i) {
          assert(ours[i] == ref[i]);
        }
      }
    }
  }

  std::cout << "PASS: Port Menu filter (default lr_minus + minus + send-back), atomic TOML, & 64 zero-alloc stable sort parity tests\n";
  return 0;
}
