// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
namespace eot::nx {
bool PresentRecoveryEnabled();
// Only the SAME guest address, written by a resolve in THIS frame, may stand
// in for an all-zero fetch. This neither repeats an older frame nor repairs
// malformed nonzero descriptors. Resource ownership remains with VideoState.
template<class Texture>
bool RecoverablePresent(const Texture& t, std::uint32_t va, std::uint64_t frame) {
 return va && frame && t.va == va && t.resolveOwned && !t.resolveProvisional &&
        t.uploaded && (t.resolvedMipMask & 1u) && t.lastResolvedFrame == frame - 1 &&
        t.resolvedOwnSerial == t.contentSerial && t.host.valid() &&
        !t.host.isDepth && !t.host.needsClear && t.host.sampleCount == 1 &&
        t.host.arraySize == 1 && t.host.depth == 1;
}
}
