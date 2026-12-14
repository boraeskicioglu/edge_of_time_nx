// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <array>
#include <cstdint>
#include <cstring>
#include <span>
namespace eot::nx {
constexpr std::size_t kPipelineCacheMax = 96u << 20;
struct PipelineCacheHeader {
 char magic[8]; std::array<std::uint8_t,32> key;
 std::uint32_t vendor, device, driver; std::array<std::uint8_t,16> uuid;
 std::uint32_t bytes, checksum, version;
};
static_assert(sizeof(PipelineCacheHeader)==80);
inline std::uint32_t CacheChecksum(std::span<const std::uint8_t> bytes) {
 static const auto table=[] {
  std::array<std::uint32_t,256> t{};
  for(std::uint32_t i=0;i<256;++i){auto v=i;for(int b=0;b<8;++b)v=(v>>1)^((v&1)?0x82f63b78u:0u);t[i]=v;}
  return t;
 }();
 std::uint32_t crc=~0u;for(auto b:bytes)crc=table[(crc^b)&255]^(crc>>8);return ~crc;
}
inline bool ValidCacheHeader(const PipelineCacheHeader& h,const PipelineCacheHeader& id,std::size_t file_size) {
 return std::memcmp(h.magic,"EOTPC01",8)==0 && h.version==1 && h.key==id.key &&
  h.vendor==id.vendor && h.device==id.device && h.driver==id.driver && h.uuid==id.uuid &&
  h.bytes>=32 && h.bytes<=kPipelineCacheMax && file_size==sizeof(h)+h.bytes;
}
inline bool ValidCachePayload(const PipelineCacheHeader& h,std::span<const std::uint8_t> data) {
 if(data.size()!=h.bytes || data.size()<32 || CacheChecksum(data)!=h.checksum)return false;
 std::uint32_t words[4];std::memcpy(words,data.data(),sizeof(words));
 return words[0]>=32 && words[0]<=data.size() && words[1]==1 && words[2]==h.vendor && words[3]==h.device &&
  std::memcmp(data.data()+16,h.uuid.data(),16)==0;
}
// No saving while compilation is active. Snapshot/SD writes are worker-only.
inline bool CacheSaveDue(std::uint64_t dirty,std::uint64_t saved,std::uint64_t now,
 std::uint64_t last_build,std::uint64_t last_save) {
 return dirty>saved && now>=last_build && now-last_build>=500 && now>=last_save &&
  now-last_save>=2000 && (dirty-saved>=64 || now-last_save>=30000);
}
}
