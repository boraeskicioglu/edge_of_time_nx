#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p out/gpu-shaders
glslangValidator -V --target-env vulkan1.2 app/shaders/probe.vert -o out/gpu-shaders/probe.vert.spv
glslangValidator -V --target-env vulkan1.2 app/shaders/probe.frag -o out/gpu-shaders/probe.frag.spv
spirv-val --target-env vulkan1.2 out/gpu-shaders/probe.vert.spv
spirv-val --target-env vulkan1.2 out/gpu-shaders/probe.frag.spv
python3 tools/embed_probe_shaders.py
