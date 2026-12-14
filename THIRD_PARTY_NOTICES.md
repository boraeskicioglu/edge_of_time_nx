# Third-party sources

This port scaffold uses GPL-3.0-or-later. See LICENSE. Original game files,
translated game code, decrypted images, shader packages and local test packages
are excluded from version control.

- EdgeOfTimeRecomp: goliath-tilers, BSD-3-Clause. The renderer stays in the pinned
  source checkout. Its copyright notices remain intact.
- sa2-nx: ChanseyIsTheBest, GPL-3.0. The static guest module link method is adapted
  from app/CMakeLists.txt. The disc extraction tool is called from this checkout,
  not copied without its license.
- nfsmw-nx: StevensND, GPL-3.0. Reference for the Horizon runtime and patched NVK
  driver build; no game-specific NFSMW hooks or PGO profiles are used.
- LostOdysseyRecomp: freefrank and contributors, GPL-3.0, as referenced through
  Ad0ky's fork at 62bdc2c9caa4d0e6e0997cc8295957d759311181. Its first-use
  pipeline-stall notes and Plume library patch informed the EOT four-part
  graphics pipeline library implementation; EOT keeps its existing static
  state and specialization constants. No game-specific hooks were copied.
- ReXGlue and Xenia-derived runtime: BSD-3-Clause. The GCC alias header follows the
  SDK fork's BSD-licensed codegen template. The GPU probe uses Plume/NVK only;
  the game bootstrap links the pinned SA2 Horizon runtime and Xenos GPU plugin.
  The official Windows SDK is used for PC baseline and code generation.
- Plume: renderbag and contributors, MIT. Horizon changes are in
  patches/plume-horizon.patch, with original file notices retained.
- Volk: Arseny Kapoulkine, MIT. The namespace-capable revision is pinned separately;
  patches/volk-horizon.patch removes dynamic loader use on Horizon.
- Vulkan headers: Khronos Group, Apache-2.0/MIT as specified by their files.
- Vulkan Memory Allocator: AMD and contributors, MIT.
- libnx: switchbrew/libnx contributors, ISC. The probe links the installed libnx.
  A copy of its license is in licenses/libnx.txt.
- devkitA64's GCC/newlib/libstdc++ runtime: retain their licenses and GCC Runtime
  Library Exception when distributing binaries; devkitPro supplies these runtimes.

The source revisions and official host SDK SHA256 are recorded in source-lock.json.
The platform probe does not link Mesa/NVK. The GPU probe links the pinned
Mesa Switch driver, with the nfsmw-nx reference patch; see licenses/mesa.rst
and licenses/mesa-MIT.txt. External Expat, zstd and zlib archives are staged
from the recorded devkitPro build image. No game shaders are part of this test.

The 0.3.0 game bootstrap also links the SDK's pinned dependencies: FFmpeg
(LGPL-2.1-or-later under its selected build configuration), libmspack (LGPL-2.1),
glslang, SPIRV-Tools/Headers, fmt, spdlog, xxHash, simde, toml++, o1heap (MIT), and the small
AES/DES implementations. Their license texts are copied from the locked source
into the local bootstrap package. The exact source revisions and dependency
submodule revisions are available in sources/rexglue-sdk at the locked commit.
This local development binary contains translated game code; it is not a
redistributable game release. Game files and generated code remain private.

The 0.4.0 native boot links the pinned EdgeOfTimeRecomp native renderer and
Plume with reviewed Horizon source-copy adapters. It uses the SDK runtime
without the Xenos GPU emulation plugin. Original renderer copyright notices
remain intact. SMOL-V (Aras Pranckevicius, MIT) decodes the translated shaders;
zstd (BSD/GPL dual license, BSD license included) decompresses the native
cache. Their license texts and EdgeOfTimeRecomp's BSD license are included
in the private local package. XenosRecomp and PKZLib are host preparation
tools; they are not renderer libraries linked into the native NRO.

The separate deko3d bring-up target (`native/deko3d`, locked in
`config/deko3d-sources.json`) uses banjo-nx's Plume deko3d backend as vendored
and adapted by sa2-nx (MIT), and its `deko3d_glsl.py` converter (GPL-3.0).
It retains EOT's own shader translator and native game frontend; reNut's
renderer is not copied. The command reservation workaround follows
StevensND/nfsmw-nx's deko3d guide and devlog. UAM is by fincs/devkitPro
(zlib, Mesa's imported files MIT), with SwitchWakerHD's compiler patches
(MPL-2.0) and banjo-nx's passes. SPIRV-Cross is Khronos/Arm (Apache-2.0).
deko3d is fincs/devkitPro (zlib). The validation NRO includes private EOT
shader derivatives and is a local development artifact. It does not link
Mesa/NVK or the game runtime. This does not change the Vulkan game delivery.
The 0.1.1 deko3d validation also follows renut-nx (ChanseyIsTheBest,
`f576936473d2848024f56d5212c1bd87d809a04d`): its porting notes, MIT Plume
correctness fixes originally found by sasrt-nx, and the TXQ/UBO technique
implemented by the compatible pinned SA2 GLSL pass. No Banjo game hooks,
assets or third-party permission claims are carried into EOT.

The 0.5.0-dev1 native deko3d game target retains EOT's D3D frontend, disc
hooks, audio and save paths. Its separate backend adapts renut-nx's MIT
lazy GLSL source ownership (2026-11-01, same pinned revision), with EOT's
additional 8 MiB recent-text limit and default-source hash shortcut. EOT's
own XenosRecomp emits Full/PositionOnly/Velocity variants; no Banjo shader
math, game hooks or game assets are substituted. The indexed shader archive,
bounded uniform copies and incremental PSO writer are local integration code.
The private game NRO and shader archive contain translated/derived game code;
they remain local development artifacts. The earlier validation target and
Vulkan game delivery remain separate.

The 0.5.0-dev3 backend additionally adapts renut-nx's MIT Plume per-stage
shader binding correction (2026-10-28, same pinned revision). Its shader
specialization and safe early-depth methods are applied to EOT's own shaders
and pipeline state, with EOT-specific guards and independent compiler checks.
The renderer/shader porting notes are credited in
`docs/deko3d-game-0.5.0-dev3.md`; Banjo game addresses and DSP hooks are not used.

The 0.5.0-ult1 Switch build uses ChanseyIsTheBest's renut_nx_ultimate_base at
`efe4cfb99b1a79b3f6e8903e36f4cddbc2747c54`. The base provides its BSD-3-Clause
ReXGlue SDK and upstream dependencies, MIT Plume and the zlib/Mesa-derived UAM.
Its GPL-3.0 host-side `vec_byteswap.py` and `fp_sign_ops.py` post-process the
EOT recompilation sources. Component licenses are provided with the update.

The 0.5.0-ult2 renderer adapts Banjo/Renut's draw-based colour resolve technique
and enables the per-image barrier optimizations from the Ultimate Base Plume
backend (MIT). Its resolve fragment shader uses the project's existing host
descriptor table and push constants.
