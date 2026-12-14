// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

struct ZSTD_DDict_s;
struct ZSTD_DCtx_s;

namespace eot::nx::deko {

// Version 2 dictionary-compressed DKSH cache (inspired by Renut Ultimate Base
// Port 510) paired with an unlocked append-only live SD cache (Port 525).
class ZstdDkshCache {
public:
    ZstdDkshCache() = default;
    ~ZstdDkshCache();
    ZstdDkshCache(const ZstdDkshCache&) = delete;
    ZstdDkshCache& operator=(const ZstdDkshCache&) = delete;

    // Read-only dictionary-compressed offline archive ("EOTZDK2\0").
    bool OpenPacked(const std::string& path, std::string& error);
    // Optional writable live SD cache ("BDKC" v1, tag "uam110-sw8-bnx5").
    bool OpenLive(const std::string& path, std::string& error);
    void Close();

    bool Contains(uint64_t key) const;
    bool Lookup(uint64_t key, std::vector<uint8_t>& dksh);
    void StoreLive(uint64_t key, const std::vector<uint8_t>& dksh);

    uint32_t PackedCount() const { return static_cast<uint32_t>(entries_.size()); }
    uint32_t DictBytes() const { return dictBytes_; }
    uint64_t UnpackedRecords() const { return unpackedRecords_.load(std::memory_order_relaxed); }
    uint64_t UnpackedBytes() const { return unpackedBytes_.load(std::memory_order_relaxed); }
    uint64_t UnpackedUs() const { return unpackedUs_.load(std::memory_order_relaxed); }
    uint64_t LiveHits() const { return liveHits_.load(std::memory_order_relaxed); }
    uint64_t LiveStores() const { return liveStores_.load(std::memory_order_relaxed); }
    uint64_t FailedRecords() const { return failedRecords_.load(std::memory_order_relaxed); }

private:
    struct PackedEntry {
        uint64_t key;
        uint64_t offset;
        uint32_t packed;
        uint32_t raw;
    };
    struct LiveLoc {
        uint64_t offset;
        uint32_t size;
    };

    std::FILE* packedFile_ = nullptr;
    std::vector<PackedEntry> entries_;
    ZSTD_DDict_s* ddict_ = nullptr;
    ZSTD_DCtx_s* dctx_ = nullptr;
    uint32_t dictBytes_ = 0;
    std::mutex packedMutex_;

    std::FILE* liveFile_ = nullptr;
    uint64_t liveEnd_ = 0;
    std::unordered_map<uint64_t, LiveLoc> liveMap_;
    mutable std::mutex liveMutex_;
    uint64_t lastFlushMs_ = 0;

    std::atomic<uint64_t> unpackedRecords_{0};
    std::atomic<uint64_t> unpackedBytes_{0};
    std::atomic<uint64_t> unpackedUs_{0};
    std::atomic<uint64_t> liveHits_{0};
    std::atomic<uint64_t> liveStores_{0};
    std::atomic<uint64_t> failedRecords_{0};
};

}  // namespace eot::nx::deko
