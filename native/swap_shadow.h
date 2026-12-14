// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <bit>
#include <cstdint>
#include <cstring>
#include <limits>
namespace eot::nx {
inline constexpr std::uint32_t kSwapShadowOffset=15232,kSwapShadowBytes=52,kSwapCountOffset=16952;
inline constexpr std::uint32_t kTimeoutSwapReturn=0x8223cb58;
inline bool SwapAddressesValid(std::uint32_t device,std::uint32_t front) {
 return device && front && device<=std::numeric_limits<std::uint32_t>::max()-kSwapCountOffset-4 &&
  front<=std::numeric_limits<std::uint32_t>::max()-kSwapShadowBytes;
}
inline bool IsTimeoutResubmit(std::uint32_t device,std::uint32_t front,std::uint32_t lr) {
 return SwapAddressesValid(device,front) && lr==kTimeoutSwapReturn && front==device+kSwapShadowOffset;
}
inline std::uint32_t ReadSwapWord(const std::uint8_t* p) {
 std::uint32_t value;std::memcpy(&value,p,4);
 if constexpr(std::endian::native==std::endian::little)value=std::byteswap(value);return value;
}
inline void WriteSwapWord(std::uint8_t* p,std::uint32_t value) {
 if constexpr(std::endian::native==std::endian::little)value=std::byteswap(value);std::memcpy(p,&value,4);
}
inline void RecordSwapShadow(std::uint8_t* device,const std::uint8_t* front) {
 // Original disc 822352E8..82235304 and 82235378..82235388.
 WriteSwapWord(device+kSwapCountOffset,ReadSwapWord(device+kSwapCountOffset)+1u);
 std::memmove(device+kSwapShadowOffset,front,kSwapShadowBytes);
}
bool PrepareNativeSwap(std::uint8_t* base,std::uint32_t device,std::uint32_t front,std::uint32_t lr);
}
