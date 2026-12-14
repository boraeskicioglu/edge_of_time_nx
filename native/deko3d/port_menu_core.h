// SPDX-License-Identifier: GPL-3.0-or-later
// Pure C++20 Port Menu button state machine and comment-preserving atomic TOML updater.
// Shared between Switch runtime (port_menu.cpp) and host unit tests (deko_port_menu_test.cpp).
#pragma once

#include <atomic>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace eot::nx::deko {

// Matches libnx HidNpadButton bits (static_assert verified in window_switch.cpp / port_menu.cpp).
inline constexpr uint64_t kPadBtnL = uint64_t(1) << 6;
inline constexpr uint64_t kPadBtnR = uint64_t(1) << 7;
inline constexpr uint64_t kPadBtnMinus = uint64_t(1) << 11;
inline constexpr uint16_t kXInputBack = 0x0020u;

enum class PortMenuCombo : int {
  kMinus = 0,
  kLRMinus = 1,
};

struct PortMenuFilterState {
  std::atomic<bool> open{false};
  std::atomic<int> combo{static_cast<int>(PortMenuCombo::kLRMinus)};
  std::atomic<int> send_back_polls{0};
  // Single-thread (input poll) edge-tracking state:
  bool trigger_was_held = false;
  uint64_t swallow_until_release = 0;

  void RequestOpen(bool want_open) {
    open.store(want_open, std::memory_order_release);
  }
  void RequestSendBack(int polls = 14) {
    open.store(false, std::memory_order_release);
    send_back_polls.store(polls, std::memory_order_release);
  }

  // Filters player-1 Switch HID buttons before Xbox mapping.
  // Returns filtered HID buttons; optionally sets *inject_xinput to inject X_INPUT_GAMEPAD_BACK.
  uint64_t FilterButtons(uint64_t held, uint16_t* inject_xinput) {
    if (inject_xinput) *inject_xinput = 0;
    const auto mode = static_cast<PortMenuCombo>(combo.load(std::memory_order_relaxed));
    const uint64_t trig_mask = (mode == PortMenuCombo::kLRMinus)
                                   ? (kPadBtnL | kPadBtnR | kPadBtnMinus)
                                   : kPadBtnMinus;
    const bool trig_held = (held & trig_mask) == trig_mask;
    if (trig_held && !trigger_was_held) {
      const bool now_open = !open.load(std::memory_order_acquire);
      open.store(now_open, std::memory_order_release);
      if (now_open)
        send_back_polls.store(0, std::memory_order_relaxed);
      swallow_until_release |= trig_mask;
    }
    trigger_was_held = trig_held;

    // Keep swallowing trigger buttons until released so closing the menu never leaks Minus/L/R to the game.
    swallow_until_release &= held;
    uint64_t out = held & ~swallow_until_release;
    if (mode == PortMenuCombo::kMinus)
      out &= ~kPadBtnMinus;

    if (open.load(std::memory_order_acquire)) {
      return 0;
    }

    int rem = send_back_polls.load(std::memory_order_relaxed);
    if (rem > 0) {
      send_back_polls.store(rem - 1, std::memory_order_relaxed);
      if (inject_xinput) *inject_xinput = kXInputBack;
    }
    return out;
  }
};

struct TomlEntry {
  std::string key;
  std::string value_literal;  // e.g. "true", "30", "1.00", "\"720p\""
};

inline std::string TrimSpaces(std::string_view sv) {
  size_t b = 0;
  while (b < sv.size() && (sv[b] == ' ' || sv[b] == '\t' || sv[b] == '\r')) ++b;
  size_t e = sv.size();
  while (e > b && (sv[e - 1] == ' ' || sv[e - 1] == '\t' || sv[e - 1] == '\r')) --e;
  return std::string(sv.substr(b, e - b));
}

// Updates existing top-level TOML keys in place (preserving comments, blank lines,
// unknown keys, and any [section] tables) and appends missing keys cleanly at the
// end of the top-level root section (before the first [section] header if any).
inline std::string UpdateTomlText(std::string_view existing, const std::vector<TomlEntry>& entries) {
  std::vector<std::string> lines;
  {
    std::string cur;
    for (size_t i = 0; i < existing.size(); ++i) {
      char c = existing[i];
      if (c == '\r') continue;
      if (c == '\n') {
        lines.push_back(std::move(cur));
        cur.clear();
      } else {
        cur.push_back(c);
      }
    }
    if (!cur.empty()) lines.push_back(std::move(cur));
  }

  std::vector<bool> written(entries.size(), false);
  bool in_section = false;
  size_t first_section_line = lines.size();

  for (size_t li = 0; li < lines.size(); ++li) {
    const std::string trimmed = TrimSpaces(lines[li]);
    if (trimmed.empty() || trimmed[0] == '#') continue;
    if (trimmed[0] == '[') {
      if (!in_section) {
        in_section = true;
        first_section_line = li;
      }
      continue;
    }
    if (in_section) continue;
    const size_t eq = trimmed.find('=');
    if (eq == std::string::npos) continue;
    const std::string key = TrimSpaces(std::string_view(trimmed).substr(0, eq));
    for (size_t ei = 0; ei < entries.size(); ++ei) {
      if (entries[ei].key == key) {
        lines[li] = entries[ei].key + " = " + entries[ei].value_literal;
        written[ei] = true;
        break;
      }
    }
  }

  std::vector<std::string> to_insert;
  for (size_t ei = 0; ei < entries.size(); ++ei) {
    if (!written[ei])
      to_insert.push_back(entries[ei].key + " = " + entries[ei].value_literal);
  }
  if (!to_insert.empty()) {
    lines.insert(lines.begin() + static_cast<std::ptrdiff_t>(first_section_line),
                 to_insert.begin(), to_insert.end());
  }

  std::string out;
  for (const auto& l : lines) {
    out += l;
    out.push_back('\n');
  }
  return out;
}

inline bool SaveTomlFileAtomic(const std::filesystem::path& path,
                               const std::vector<TomlEntry>& entries,
                               std::string& error_out) {
  std::string existing;
  {
    std::ifstream in(path, std::ios::binary);
    if (in) {
      std::ostringstream ss;
      ss << in.rdbuf();
      existing = ss.str();
    }
  }
  const std::string updated = UpdateTomlText(existing, entries);
  std::error_code ec;
  if (path.has_parent_path())
    std::filesystem::create_directories(path.parent_path(), ec);

  const auto tmp = std::filesystem::path(path.string() + ".tmp");
  {
    FILE* f = std::fopen(tmp.string().c_str(), "wb");
    if (!f) {
      error_out = "Dosya acilamadi: " + tmp.string();
      return false;
    }
    const size_t n = std::fwrite(updated.data(), 1, updated.size(), f);
    const int fl = std::fflush(f);
    const int cl = std::fclose(f);
    if (n != updated.size() || fl != 0 || cl != 0) {
      std::remove(tmp.string().c_str());
      error_out = "Yazma hatasi: " + tmp.string();
      return false;
    }
  }
  // On Switch FAT32/SDMC, remove target before rename if rename fails on existing file.
  if (std::rename(tmp.string().c_str(), path.string().c_str()) != 0) {
    std::remove(path.string().c_str());
    if (std::rename(tmp.string().c_str(), path.string().c_str()) != 0) {
      std::remove(tmp.string().c_str());
      error_out = "Yeniden adlandirma hatasi: " + path.string();
      return false;
    }
  }
  return true;
}

}  // namespace eot::nx::deko
