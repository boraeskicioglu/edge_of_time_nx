#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run inside the recorded devkitpro-mesa-rust image, with this workspace at /workspace.
set -euo pipefail
MESA=/workspace/sources/mesa-switch
OUTPUT=/workspace/out/mesa
mkdir -p "$OUTPUT" /usr/local/libexec
export PATH=/root/.cargo/bin:/usr/lib/llvm-15/bin:/usr/local/libexec:$PATH
export MESA_SWITCH_RUST_TARGET=aarch64-unknown-linux-gnu
export LLVM_CONFIG=/usr/bin/llvm-config-15
cp "$MESA/bindgen-switch-wrapper.sh" /usr/local/libexec/bindgen
cp "$MESA/bindgen-atomic-shim.h" /usr/local/libexec/bindgen-atomic-shim.h
cp "$MESA/rustc-switch-wrapper.sh" /usr/local/libexec/rustc
sed -i 's/\r$//' /usr/local/libexec/{rustc,bindgen}
chmod +x /usr/local/libexec/{rustc,bindgen}
rustup target add "$MESA_SWITCH_RUST_TARGET"
if [[ ! -d /usr/lib/llvm-15/lib/clang/15/include ]]; then
    ln -s /usr/lib/llvm-15/lib/clang/15.0.6/include /usr/lib/llvm-15/lib/clang/15
fi
cp "$MESA/src/gallium/winsys/nouveau/drm/nouveau.h" /opt/devkitpro/portlibs/switch/include/
cp "$MESA/src/nouveau/headers/nv_device_info.h" /opt/devkitpro/portlibs/switch/include/
if [[ ! -f "$OUTPUT/host/meson-private/coredata.dat" ]]; then
    meson setup "$OUTPUT/host" "$MESA" --buildtype=release \
        -Dvulkan-drivers= -Dgallium-drivers= -Dshader-cache=disabled -Dplatforms= \
        -Dglx=disabled -Degl=disabled -Dopengl=false -Dgles1=disabled -Dgles2=disabled \
        -Dtools=[] -Dllvm=enabled -Dshared-llvm=enabled \
        -Dmesa-clc=enabled -Dprecomp-compiler=enabled -Dinstall-mesa-clc=true
fi
ninja -C "$OUTPUT/host" -j4 src/compiler/clc/mesa_clc src/compiler/spirv/vtn_bindgen2
export PATH="$OUTPUT/host/src/compiler/clc:$OUTPUT/host/src/compiler/spirv:$PATH"
if [[ ! -f "$OUTPUT/switch/meson-private/coredata.dat" && -f "$OUTPUT/switch/build.ninja" ]]; then
    # A failed native compiler probe can be retried without discarding the C objects.
    ninja -C "$OUTPUT/switch" -t clean -r rust_COMPILER_FOR_BUILD
fi
if [[ ! -f "$OUTPUT/switch/meson-private/coredata.dat" ]]; then
    meson setup "$OUTPUT/switch" "$MESA" --cross-file "$MESA/switch_cross_file.txt" \
        --default-library=static --prefix=/opt/devkitpro/portlibs/switch --libdir=lib \
        --buildtype=release -Doptimization=2 -Db_lto=false -Db_ndebug=true \
        -Dvulkan-drivers=nouveau -Dgallium-drivers= -Dgallium-rusticl=false \
        -Dplatforms=switch -Dglx=disabled -Degl=disabled -Dopengl=false \
        -Dgles1=disabled -Dgles2=disabled -Dshader-cache=enabled -Dxmlconfig=enabled \
        -Dexpat=enabled -Dtools=[] -Dllvm=disabled -Dshared-glapi=disabled \
        -Dshared-llvm=disabled -Dmesa-clc=system -Dprecomp-compiler=system \
        -Dcpp_rtti=false -Dbuild-tests=false
fi
ninja -C "$OUTPUT/switch" -j4 src/nouveau/vulkan/libvulkan.a
# Stage only the actual static driver and headers; no system installation.
mkdir -p "$OUTPUT/sdk/lib" "$OUTPUT/sdk/include"
cp "$OUTPUT/switch/src/nouveau/vulkan/libvulkan.a" "$OUTPUT/sdk/lib/"
# Host BFD can try an old LLVM plugin on Rust objects and omit their symbols.
# Rebuild the archive index with the cross tool used by the NRO linker.
/opt/devkitpro/devkitA64/bin/aarch64-none-elf-ranlib "$OUTPUT/sdk/lib/libvulkan.a"
cp /opt/devkitpro/portlibs/switch/lib/{libexpat.a,libzstd.a,libz.a} "$OUTPUT/sdk/lib/"
cp -r "$MESA/include/vulkan" "$MESA/include/vk_video" "$OUTPUT/sdk/include/"
printf '%s\n' 'NVK static archive ready in out/mesa/sdk'
