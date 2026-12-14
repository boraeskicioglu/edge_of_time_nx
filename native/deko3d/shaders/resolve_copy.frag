#version 460
// banjo-dk ubo=0x20 ssbo=0x0 tex=1
#extension GL_ARB_bindless_texture : require

layout(binding = 5, std140) uniform EotHostPush { uvec4 v[6]; } pushData;
layout(location = 0) out vec4 color;

void main() {
    // CopyPushConstants starts at byte 24. The first two rect words carry
    // the signed source-minus-destination offset in host pixels.
    ivec2 translate = ivec2(uintBitsToFloat(uvec2(pushData.v[2].z, pushData.v[2].w)));
    // Point-clamp sampler in the existing EOT descriptor table.
    uvec2 handle = uvec2(pushData.v[1].z | (1u << 20u), 0u);
    // UAM uses the upper-left framebuffer origin.
    color = texelFetch(sampler2D(handle), ivec2(gl_FragCoord.xy) + translate, 0);
}
