<div align=center>

<img src="extras/icon.jpg" alt="Spider-Man: Edge of Time NX" width="30%">

</div>
<h1 align=center>Spider-Man: Edge of Time — Nintendo Switch Port</h1>

This is a native Nintendo Switch port of the Xbox 360 version of *Spider-Man: Edge of Time* (`Title ID 415608B2`, original retail disc `0.0.0.2`). It uses static PowerPC-to-AArch64 recompilation built on ReXGlue / `renut_nx_ultimate_base` (Port 757), paired with a native `Plume/deko3d` Maxwell GPU backend, precompiled shader archives, and an in-game Port Menu.

### Performance & Overclock Requirement

> [!IMPORTANT]
> **Overclocking is strongly recommended (required for playable performance).**
> Running at stock handheld clocks (`1020 / 460.8 / 1331.2 MHz`) is **not recommended** — heavy gameplay scenes are CPU-bound and can drop to ~15–17 FPS without overclocking.

* **Recommended Clocks (`sys-clk`):** **CPU `1785 MHz` / GPU `614.4 MHz` / RAM `1600 MHz`**
  * Verified on Nintendo Switch Lite at **720p**: **25–30 FPS** during gameplay.
* **Extra Headroom:** If you want higher stability or prefer lower clocks, open the in-game Port Menu (`L + R + -`) and lower **Resolution** to `540p` (`960×540`) or `native` (`1120×632`) and/or reduce **Render Scale** (e.g. `0.85`), then click **Save to TOML** and relaunch.

### In-Game Port Menu (`L + R + -`)

Press **`L + R + -` (Minus)** together at any time to open the built-in Port Menu (supports D-Pad, Left Stick, and Touchscreen):

* Pressing **`-` (Minus)** by itself opens the game's normal **Upgrades / Objectives (Back)** menu without conflict.
* **Top-Left FPS Counter** is **OFF by default** for a clean screen — you can toggle it on anytime under **`Display & HUD` → `Top-Left FPS Counter`**.
* **Live Settings (instant):** FPS Limit (`30 / 40 / 60 / Uncapped`), VSync, Bloom, Depth of Field, Motion Blur, Color Grading, Glass/Reflection Refresh, Anisotropic Filtering (`Off`–`16x`), Shadow Cascades & Distance, Secondary Camera (PIP) Scale, Brightness / Contrast / Saturation / Gamma, Aspect Ratio, Xbox Button Layout, Stick Deadzone, Mute Audio, and Port Menu Shortcut (`L + R + -` or `-` only).
* **Restart-Required Settings (Save to TOML → Relaunch):** Resolution (`480p`, `540p`, `native`, `720p`, `900p`, `1080p`), Render Scale (`0.70`–`1.00`), Shadow Map Size (`256 / 512 / 1024`), SD Card IO Read Window, Maxwell Tiled Cache, 32-bit `R10G10B10A2` RT, Hardware sRGB8 Textures, Uncompressed Swapchain, Cached Command Lists, XMA Idle-Only Wake, Lock-Free Striped Handle Lookup, and Direct Futex Critical Sections.

### How to Install

To play this game, you must provide your own legally dumped Xbox 360 copy of **Spider-Man: Edge of Time** (original retail disc `0.0.0.2`, **without** Title Update applied).

#### Setup Instructions:

1. Download the latest release package from the **Releases** page and extract the `switch/` folder to the root of your Switch SD card (creating `sdmc:/switch/edge-of-time-nx/`).
2. Create a `game_root` folder inside `sdmc:/switch/edge-of-time-nx/` (i.e. `sdmc:/switch/edge-of-time-nx/game_root/`).
3. Copy your extracted Xbox 360 retail disc files into `sdmc:/switch/edge-of-time-nx/game_root/` so that `Default.xex`, `Data/`, and `video/` sit directly inside `game_root/`.
4. Verify your SD card layout looks like this:

```text
sdmc:/switch/edge-of-time-nx/
├── eot_native_deko.nro
├── eot_native_deko.toml
├── eot_deko_shaders.eotd
├── eot_deko_shaders_v4.eotd
├── eot_deko_spec_v4.bdkz
├── eot_deko_formats.eotd
├── eot_deko_textures.eotd
├── eot_deko_queries.eotd
├── deko-profiles/
└── game_root/
    ├── Default.xex
    ├── Data/
    └── video/
```

5. Set your `sys-clk` overclock profile to **CPU `1785 MHz` / GPU `614.4 MHz` / RAM `1600 MHz`** (or higher).
6. Launch the Homebrew Menu using **Title Override** (hold **`R`** while starting any installed game) and select **Spider-Man: Edge of Time NX**.

### Notes

* **This port will NOT work in Applet Mode (Album).** Always launch Homebrew Menu via **Title Override** (holding `R` while launching a game) or a full-RAM forwarder so the game has full memory access.
* Save data, achievements, logs, and the runtime shader cache (`eot_deko_live_v4_p757.bdkc`) are stored inside `sdmc:/switch/edge-of-time-nx/`.
* On boot, the game prewarms observed GPU pipelines for ~6 seconds; any rare unpredicted shader variant compiles asynchronously in the background and is saved to `eot_deko_live_v4_p757.bdkc` for instant reuse on future launches.
* The default controller layout uses **Xbox positional mapping** (`B` = Xbox `A`, `A` = Xbox `B`, `Y` = Xbox `X`, `X` = Xbox `Y`), which can be toggled inside the `L + R + -` Port Menu under `Controls & System`.

### Configuration

`eot_native_deko.toml` lives next to the `.nro` and can be edited either directly or via **Save to TOML** inside the in-game `L + R + -` Port Menu:

* `eot_resolution` — `"480p"`, `"540p"`, `"native"` (`1120×632`), `"720p"` (default), `"900p"`, or `"1080p"`.
* `eot_render_scale` — internal resolution multiplier (`0.70`–`1.00`, default `1.0`).
* `eot_fps_limit` — frame rate cap (`30` default, `40`, `60`, or `0` for uncapped).
* `eot_switch_fps_counter` — top-left FPS overlay (`false` by default).
* `eot_port_menu_combo` — `"lr_minus"` (`L + R + -`, default) or `"minus"` (`-` only).
* `eot_deko_tiled_cache` — optional Maxwell hardware binning (`false` by default; `deko-profiles/tiled-cache.toml` enables it).
* `kernel_handle_lookup_striped` / `kernel_critsec_direct_futex` — Port 401/402 lock-free handle lookups and direct Horizon futex critical sections (`true` by default).

### How to Build

You will need:
* `devkitPro` / `devkitA64` toolchain with `libnx`, `deko3d`, `switch-zlib`, and `switch-zstd`
* `CMake` (3.25+), `Ninja`, and `Python 3.12+`
* Pinned checkouts of `EdgeOfTimeRecomp` and `renut_nx_ultimate_base` (Port 757, `c6a1beaa`)
* Legally dumped disc `0.0.0.2` codegen output under `out/disc-audit/generated/` and precompiled shader archives

Run the Switch build and validation suite:
```powershell
.\tools\build_deko_game.ps1 -Ultimate -Jobs 12
python tools\check_deko_game.py --ultimate
python tools\package_deko_game_update.py --ultimate
```

### Credits

* [goliathret / EdgeOfTimeRecomp](https://github.com/goliathret/EdgeOfTimeRecomp) (`BSD-3-Clause`) — upstream Xbox 360 static recompilation and native D3D renderer frontend.
* [ChanseyIsTheBest / renut_nx_ultimate_base](https://github.com/ChanseyIsTheBest/renut_nx_ultimate_base) (Port 757) and `sa2-nx` (`GPL-3.0`) — Horizon Switch SDK, `Plume/deko3d` backend, `uam` compiler patches, and bit-exact AArch64 post-codegen passes.
* [StevensND / nfsmw-nx](https://github.com/StevensND/nfsmw-nx) (`GPL-3.0`) — Horizon runtime and deko3d engineering references.
* Tom Clay ([ReXGlue](https://github.com/rexglue)) and the Xenia contributors — PowerPC recompilation and Xbox 360 kernel/runtime foundation.
* [renderbag / Plume](https://github.com/renderbag/plume) (`MIT`), fincs & devkitPro (`deko3d`, `uam`, `libnx`), Khronos (`SPIRV-Cross`), SwitchWakerHD, and LostOdysseyRecomp contributors.

### Legal

This project has no affiliation with Activision, Beenox, or Marvel. "Spider-Man" and "Spider-Man: Edge of Time" are trademarks of their respective owners. All Rights Reserved.

No copyrighted game assets or original Xbox 360 game data are included in this repository. We do not condone piracy and require users to supply files from their own legally owned copy of the game.

This port scaffold is licensed under **GPL-3.0-or-later**. See [LICENSE](LICENSE), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), and the `licenses/` directory for full third-party license texts.
