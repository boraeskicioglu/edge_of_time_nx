// SPDX-License-Identifier: GPL-3.0-or-later
#include "zstd_dksh_cache.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstring>
#include <zlib.h>
#include <zstd.h>

namespace eot::nx::deko {
namespace {
constexpr uint32_t kDkshMagic = 0x48534b44u;   // "DKSH"
constexpr uint32_t kZstdMagic = 0xFD2FB528u;
constexpr uint32_t kMaxBlob = 16u << 20;
constexpr uint32_t kMaxDict = 4u << 20;
constexpr char kLiveTag[16] = {'u','a','m','1','1','0','-','s','w','8','-','b','n','x','5',0};

uint32_t U32(const uint8_t* p) {
    return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}
uint64_t U64(const uint8_t* p) { return U32(p) | (uint64_t(U32(p + 4)) << 32); }
void Put32(uint8_t* p, uint32_t v) {
    p[0] = uint8_t(v); p[1] = uint8_t(v >> 8); p[2] = uint8_t(v >> 16); p[3] = uint8_t(v >> 24);
}
void Put64(uint8_t* p, uint64_t v) { Put32(p, uint32_t(v)); Put32(p + 4, uint32_t(v >> 32)); }
bool Fail(std::string& error, const char* msg) { error = msg; return false; }

uint64_t NowUs() {
    using namespace std::chrono;
    return static_cast<uint64_t>(duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count());
}
}  // namespace

ZstdDkshCache::~ZstdDkshCache() { Close(); }

void ZstdDkshCache::Close() {
    {
        std::lock_guard lock(packedMutex_);
        if (packedFile_) { std::fclose(packedFile_); packedFile_ = nullptr; }
        entries_.clear();
        if (dctx_) { ZSTD_freeDCtx(dctx_); dctx_ = nullptr; }
        if (ddict_) { ZSTD_freeDDict(ddict_); ddict_ = nullptr; }
        dictBytes_ = 0;
    }
    {
        std::lock_guard lock(liveMutex_);
        if (liveFile_) { std::fflush(liveFile_); std::fclose(liveFile_); liveFile_ = nullptr; }
        liveMap_.clear();
        liveEnd_ = 0;
    }
}

bool ZstdDkshCache::OpenPacked(const std::string& path, std::string& error) {
    std::lock_guard lock(packedMutex_);
    if (packedFile_) { std::fclose(packedFile_); packedFile_ = nullptr; }
    entries_.clear();
    if (dctx_) { ZSTD_freeDCtx(dctx_); dctx_ = nullptr; }
    if (ddict_) { ZSTD_freeDDict(ddict_); ddict_ = nullptr; }
    dictBytes_ = 0;
    error.clear();

    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (!f) return Fail(error, "cannot open zstd DKSH cache");
    if (std::fseek(f, 0, SEEK_END) != 0) { std::fclose(f); return Fail(error, "seek end failed"); }
    const long endPos = std::ftell(f);
    if (endPos < 32) { std::fclose(f); return Fail(error, "short zstd DKSH header"); }
    const uint64_t fileSize = static_cast<uint64_t>(endPos);
    std::rewind(f);

    uint8_t hdr[32]{};
    if (std::fread(hdr, 1, sizeof(hdr), f) != sizeof(hdr)) {
        std::fclose(f); return Fail(error, "header read failed");
    }
    if (std::memcmp(hdr, "EOTZDK2\0", 8) != 0 || U32(hdr + 8) != 2u) {
        std::fclose(f); return Fail(error, "unsupported zstd DKSH magic/version");
    }
    const uint32_t count = U32(hdr + 12);
    const uint32_t dictSize = U32(hdr + 16);
    const uint32_t indexCrc = U32(hdr + 20);
    const uint64_t expectedSize = U64(hdr + 24);
    const uint64_t indexBytes = uint64_t(count) * 24u;
    if (!count || count > 250000u || dictSize > kMaxDict || expectedSize != fileSize ||
        uint64_t(32) + dictSize + indexBytes > fileSize) {
        std::fclose(f); return Fail(error, "invalid zstd DKSH bounds");
    }
    std::vector<uint8_t> dict(dictSize);
    if (dictSize && std::fread(dict.data(), 1, dictSize, f) != dictSize) {
        std::fclose(f); return Fail(error, "dictionary read failed");
    }
    std::vector<uint8_t> idx(static_cast<size_t>(indexBytes));
    if (std::fread(idx.data(), 1, idx.size(), f) != idx.size()) {
        std::fclose(f); return Fail(error, "index read failed");
    }
    if (crc32(0, idx.data(), static_cast<uInt>(idx.size())) != indexCrc) {
        std::fclose(f); return Fail(error, "index crc mismatch");
    }
    const uint64_t dataStart = uint64_t(32) + dictSize + indexBytes;
    std::vector<PackedEntry> parsed;
    parsed.reserve(count);
    for (uint32_t i = 0; i < count; ++i) {
        const uint8_t* p = idx.data() + uint64_t(i) * 24u;
        PackedEntry e{U64(p), U64(p + 8), U32(p + 16), U32(p + 20)};
        if (!e.packed || e.raw < 64u || e.raw > kMaxBlob || e.packed > kMaxBlob + 65536u ||
            e.offset < dataStart || e.offset > fileSize || e.packed > fileSize - e.offset) {
            std::fclose(f); return Fail(error, "invalid zstd DKSH entry");
        }
        if (!parsed.empty() && e.key <= parsed.back().key) {
            std::fclose(f); return Fail(error, "unsorted or duplicate zstd DKSH key");
        }
        parsed.push_back(e);
    }
    ZSTD_DCtx* dctx = ZSTD_createDCtx();
    if (!dctx) { std::fclose(f); return Fail(error, "ZSTD_createDCtx failed"); }
    ZSTD_DDict* ddict = nullptr;
    if (dictSize) {
        ddict = ZSTD_createDDict(dict.data(), dict.size());
        if (!ddict) { ZSTD_freeDCtx(dctx); std::fclose(f); return Fail(error, "ZSTD_createDDict failed"); }
    }
    packedFile_ = f;
    entries_ = std::move(parsed);
    dctx_ = dctx;
    ddict_ = ddict;
    dictBytes_ = dictSize;
    return true;
}

bool ZstdDkshCache::OpenLive(const std::string& path, std::string& error) {
    std::lock_guard lock(liveMutex_);
    if (liveFile_) { std::fclose(liveFile_); liveFile_ = nullptr; }
    liveMap_.clear();
    liveEnd_ = 0;
    error.clear();

    std::FILE* f = std::fopen(path.c_str(), "r+b");
    bool fresh = (f == nullptr);
    if (f) {
        uint8_t head[24]{};
        if (std::fread(head, 1, sizeof(head), f) == sizeof(head) &&
            std::memcmp(head, "BDKC", 4) == 0 && U32(head + 4) == 1u &&
            std::memcmp(head + 8, kLiveTag, 16) == 0) {
            uint64_t off = 24;
            uint8_t rh[12]{};
            while (std::fread(rh, 1, sizeof(rh), f) == sizeof(rh)) {
                const uint64_t key = U64(rh);
                const uint32_t sz = U32(rh + 8);
                if (sz < 64u || sz > kMaxBlob) break;
                uint8_t magic[4]{};
                if (std::fread(magic, 1, 4, f) != 4 || U32(magic) != kDkshMagic) break;
                if (std::fseek(f, static_cast<long>(sz - 4u), SEEK_CUR) != 0) break;
                liveMap_[key] = LiveLoc{off + 12u, sz};
                off += 12u + sz;
            }
            liveEnd_ = off;
            std::fseek(f, static_cast<long>(liveEnd_), SEEK_SET);
        } else {
            std::fclose(f);
            f = nullptr;
            fresh = true;
        }
    }
    if (fresh) {
        f = std::fopen(path.c_str(), "w+b");
        if (!f) return Fail(error, "cannot create live DKSH cache");
        uint8_t head[24]{};
        std::memcpy(head, "BDKC", 4);
        Put32(head + 4, 1u);
        std::memcpy(head + 8, kLiveTag, 16);
        if (std::fwrite(head, 1, sizeof(head), f) != sizeof(head)) {
            std::fclose(f); return Fail(error, "live header write failed");
        }
        std::fflush(f);
        liveEnd_ = 24;
    }
    liveFile_ = f;
    lastFlushMs_ = NowUs() / 1000u;
    return true;
}

bool ZstdDkshCache::Contains(uint64_t key) const {
    const auto it = std::lower_bound(entries_.begin(), entries_.end(), key,
        [](const PackedEntry& e, uint64_t k) { return e.key < k; });
    if (it != entries_.end() && it->key == key) return true;
    std::lock_guard lock(liveMutex_);
    return liveMap_.find(key) != liveMap_.end();
}

bool ZstdDkshCache::Lookup(uint64_t key, std::vector<uint8_t>& dksh) {
    // 1. Check read-only zstd-dictionary-compressed offline cache first (immutable index).
    const auto it = std::lower_bound(entries_.begin(), entries_.end(), key,
        [](const PackedEntry& e, uint64_t k) { return e.key < k; });
    if (it != entries_.end() && it->key == key) {
        const uint64_t t0 = NowUs();
        std::lock_guard lock(packedMutex_);
        if (!packedFile_) return false;
        std::vector<uint8_t> buf(it->packed);
        if (std::fseek(packedFile_, static_cast<long>(it->offset), SEEK_SET) != 0 ||
            std::fread(buf.data(), 1, buf.size(), packedFile_) != buf.size()) {
            failedRecords_.fetch_add(1, std::memory_order_relaxed);
            return false;
        }
        if (buf.size() >= 64u && U32(buf.data()) == kDkshMagic && buf.size() == it->raw) {
            dksh.swap(buf);
            unpackedRecords_.fetch_add(1, std::memory_order_relaxed);
            unpackedBytes_.fetch_add(dksh.size(), std::memory_order_relaxed);
            unpackedUs_.fetch_add(NowUs() - t0, std::memory_order_relaxed);
            return true;
        }
        if (buf.size() < 16u || U32(buf.data()) != kZstdMagic) {
            failedRecords_.fetch_add(1, std::memory_order_relaxed);
            return false;
        }
        std::vector<uint8_t> raw(it->raw);
        const size_t rc = ddict_
            ? ZSTD_decompress_usingDDict(dctx_, raw.data(), raw.size(), buf.data(), buf.size(), ddict_)
            : ZSTD_decompressDCtx(dctx_, raw.data(), raw.size(), buf.data(), buf.size());
        if (ZSTD_isError(rc) || rc != it->raw || raw.size() < 64u || U32(raw.data()) != kDkshMagic) {
            failedRecords_.fetch_add(1, std::memory_order_relaxed);
            return false;
        }
        dksh.swap(raw);
        unpackedRecords_.fetch_add(1, std::memory_order_relaxed);
        unpackedBytes_.fetch_add(dksh.size(), std::memory_order_relaxed);
        unpackedUs_.fetch_add(NowUs() - t0, std::memory_order_relaxed);
        return true;
    }

    // 2. Check live persistent SD cache.
    std::lock_guard lock(liveMutex_);
    if (!liveFile_) return false;
    const auto lit = liveMap_.find(key);
    if (lit == liveMap_.end()) return false;
    std::vector<uint8_t> raw(lit->second.size);
    if (std::fseek(liveFile_, static_cast<long>(lit->second.offset), SEEK_SET) != 0 ||
        std::fread(raw.data(), 1, raw.size(), liveFile_) != raw.size() ||
        raw.size() < 64u || U32(raw.data()) != kDkshMagic) {
        failedRecords_.fetch_add(1, std::memory_order_relaxed);
        return false;
    }
    dksh.swap(raw);
    liveHits_.fetch_add(1, std::memory_order_relaxed);
    return true;
}

void ZstdDkshCache::StoreLive(uint64_t key, const std::vector<uint8_t>& dksh) {
    if (dksh.size() < 64u || dksh.size() > kMaxBlob || U32(dksh.data()) != kDkshMagic) return;
    std::lock_guard lock(liveMutex_);
    if (!liveFile_ || liveMap_.find(key) != liveMap_.end()) return;
    if (std::fseek(liveFile_, static_cast<long>(liveEnd_), SEEK_SET) != 0) return;
    uint8_t rh[12]{};
    Put64(rh, key);
    Put32(rh + 8, static_cast<uint32_t>(dksh.size()));
    if (std::fwrite(rh, 1, sizeof(rh), liveFile_) != sizeof(rh) ||
        std::fwrite(dksh.data(), 1, dksh.size(), liveFile_) != dksh.size()) {
        return;
    }
    liveMap_[key] = LiveLoc{liveEnd_ + 12u, static_cast<uint32_t>(dksh.size())};
    liveEnd_ += 12u + dksh.size();
    liveStores_.fetch_add(1, std::memory_order_relaxed);
    const uint64_t nowMs = NowUs() / 1000u;
    if (nowMs - lastFlushMs_ >= 1000u) {
        std::fflush(liveFile_);
        lastFlushMs_ = nowMs;
    }
}

}  // namespace eot::nx::deko
