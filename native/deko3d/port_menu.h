// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <filesystem>

namespace rex::ui {
class ImGuiDrawer;
}

namespace eot::nx::deko {

// Attaches the Minus-triggered Switch Port Menu dialog to the ImGuiDrawer.
// config_path should point to eot_native_deko.toml next to the NRO.
void InitPortMenu(rex::ui::ImGuiDrawer* drawer, std::filesystem::path config_path);
void ShutdownPortMenu();

// Fast lock-free check used by OverlayDrawHook: returns false (0 overhead) when menu is closed.
bool PortMenuWantsDraw();

}  // namespace eot::nx::deko
