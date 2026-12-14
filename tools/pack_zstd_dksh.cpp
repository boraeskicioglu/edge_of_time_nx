// SPDX-License-Identifier: GPL-3.0-or-later
// Host tool: trains a 128 KB zstd dictionary over DKSH shader variants and
// packs them into an indexed EOTZDK2 archive, then verifies every record!
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>
#include <zlib.h>
#include <zstd.h>
#include <zdict.h>

namespace {
constexpr uint32_t kDkshMagic = 0x48534b44u;
void Put32(uint8_t* p, uint32_t v) {
    p[0] = uint8_t(v); p[1] = uint8_t(v >> 8); p[2] = uint8_t(v >> 16); p[3] = uint8_t(v >> 24);
}
void Put64(uint8_t* p, uint64_t v) { Put32(p, uint32_t(v)); Put32(p + 4, uint32_t(v >> 32)); }

struct Item {
    uint64_t key;
    std::string path;
    std::vector<uint8_t> raw;
    std::vector<uint8_t> packed;
};
}  // namespace

int main(int argc, char** argv) {
    if (argc < 4) {
        std::cerr << "Usage: pack_zstd_dksh <manifest.tsv> <out.bdkz> <level> [dict_bytes]\n";
        return 2;
    }
    const std::string manifestPath = argv[1];
    const std::string outPath = argv[2];
    const int level = std::stoi(argv[3]);
    const size_t dictCap = argc >= 5 ? static_cast<size_t>(std::stoul(argv[4])) : 131072u;

    std::ifstream mf(manifestPath);
    if (!mf) { std::cerr << "cannot open manifest\n"; return 1; }
    std::vector<Item> items;
    std::string line;
    while (std::getline(mf, line)) {
        if (line.empty()) continue;
        const size_t tab = line.find('\t');
        if (tab == std::string::npos) { std::cerr << "bad manifest line\n"; return 1; }
        Item it;
        it.key = std::stoull(line.substr(0, tab), nullptr, 16);
        it.path = line.substr(tab + 1);
        std::ifstream f(it.path, std::ios::binary | std::ios::ate);
        if (!f) { std::cerr << "cannot open " << it.path << "\n"; return 1; }
        const auto sz = f.tellg();
        if (sz < 64) { std::cerr << "short DKSH " << it.path << "\n"; return 1; }
        it.raw.resize(static_cast<size_t>(sz));
        f.seekg(0);
        f.read(reinterpret_cast<char*>(it.raw.data()), sz);
        uint32_t magic = 0;
        std::memcpy(&magic, it.raw.data(), 4);
        if (magic != kDkshMagic) { std::cerr << "bad magic " << it.path << "\n"; return 1; }
        items.push_back(std::move(it));
    }
    if (items.empty()) { std::cerr << "empty manifest\n"; return 1; }

    // Deduplicate and sort by FNV-1a key.
    std::sort(items.begin(), items.end(), [](const Item& a, const Item& b) { return a.key < b.key; });
    std::vector<Item> unique;
    unique.reserve(items.size());
    for (auto& it : items) {
        if (!unique.empty() && unique.back().key == it.key) {
            if (unique.back().raw != it.raw) {
                std::cerr << "key collision with distinct DKSH for " << std::hex << it.key << "\n";
                return 1;
            }
            continue;
        }
        unique.push_back(std::move(it));
    }
    items = std::move(unique);

    // Train dictionary on up to 4,000 evenly-spaced samples (exact shader-variant-predictor.md rule).
    std::vector<uint8_t> dict;
    if (dictCap > 0 && items.size() >= 16) {
        const size_t nSamples = std::min<size_t>(items.size(), 4000u);
        std::vector<size_t> sizes;
        sizes.reserve(nSamples);
        size_t totalSampleBytes = 0;
        for (size_t i = 0; i < nSamples; ++i) {
            const size_t idx = (i * items.size()) / nSamples;
            sizes.push_back(items[idx].raw.size());
            totalSampleBytes += items[idx].raw.size();
        }
        std::vector<uint8_t> sampleBuf;
        sampleBuf.reserve(totalSampleBytes);
        for (size_t i = 0; i < nSamples; ++i) {
            const size_t idx = (i * items.size()) / nSamples;
            const auto& r = items[idx].raw;
            sampleBuf.insert(sampleBuf.end(), r.begin(), r.end());
        }
        dict.resize(dictCap);
        const size_t dsz = ZDICT_trainFromBuffer(dict.data(), dict.size(),
                                                 sampleBuf.data(), sizes.data(),
                                                 static_cast<unsigned>(sizes.size()));
        if (ZDICT_isError(dsz)) {
            std::cerr << "ZDICT_trainFromBuffer warning: " << ZDICT_getErrorName(dsz) << "; falling back to no dict\n";
            dict.clear();
        } else {
            dict.resize(dsz);
        }
    }

    ZSTD_CCtx* cctx = ZSTD_createCCtx();
    ZSTD_CDict* cdict = dict.empty() ? nullptr : ZSTD_createCDict(dict.data(), dict.size(), level);
    ZSTD_DCtx* dctx = ZSTD_createDCtx();
    ZSTD_DDict* ddict = dict.empty() ? nullptr : ZSTD_createDDict(dict.data(), dict.size());

    uint64_t rawTotal = 0, packedTotal = 0;
    std::vector<uint8_t> verifyBuf;
    for (auto& it : items) {
        rawTotal += it.raw.size();
        const size_t bound = ZSTD_compressBound(it.raw.size());
        std::vector<uint8_t> comp(bound);
        const size_t csz = cdict
            ? ZSTD_compress_usingCDict(cctx, comp.data(), comp.size(), it.raw.data(), it.raw.size(), cdict)
            : ZSTD_compressCCtx(cctx, comp.data(), comp.size(), it.raw.data(), it.raw.size(), level);
        if (ZSTD_isError(csz)) {
            std::cerr << "compress failed: " << ZSTD_getErrorName(csz) << "\n";
            return 1;
        }
        if (csz < it.raw.size()) {
            comp.resize(csz);
            verifyBuf.resize(it.raw.size());
            const size_t rsz = ddict
                ? ZSTD_decompress_usingDDict(dctx, verifyBuf.data(), verifyBuf.size(), comp.data(), comp.size(), ddict)
                : ZSTD_decompressDCtx(dctx, verifyBuf.data(), verifyBuf.size(), comp.data(), comp.size());
            if (ZSTD_isError(rsz) || rsz != it.raw.size() || verifyBuf != it.raw) {
                std::cerr << "round-trip verify failed!\n";
                return 1;
            }
            it.packed = std::move(comp);
        } else {
            it.packed = it.raw;
        }
        packedTotal += it.packed.size();
    }
    if (ddict) ZSTD_freeDDict(ddict);
    ZSTD_freeDCtx(dctx);
    if (cdict) ZSTD_freeCDict(cdict);
    ZSTD_freeCCtx(cctx);

    const uint64_t indexBytes = uint64_t(items.size()) * 24u;
    const uint64_t dataStart = 32u + dict.size() + indexBytes;
    const uint64_t fileSize = dataStart + packedTotal;
    std::vector<uint8_t> index(static_cast<size_t>(indexBytes));
    uint64_t off = dataStart;
    for (size_t i = 0; i < items.size(); ++i) {
        uint8_t* p = index.data() + i * 24u;
        Put64(p, items[i].key);
        Put64(p + 8, off);
        Put32(p + 16, static_cast<uint32_t>(items[i].packed.size()));
        Put32(p + 20, static_cast<uint32_t>(items[i].raw.size()));
        off += items[i].packed.size();
    }
    const uint32_t idxCrc = crc32(0, index.data(), static_cast<uInt>(index.size()));

    uint8_t hdr[32]{};
    std::memcpy(hdr, "EOTZDK2\0", 8);
    Put32(hdr + 8, 2u);
    Put32(hdr + 12, static_cast<uint32_t>(items.size()));
    Put32(hdr + 16, static_cast<uint32_t>(dict.size()));
    Put32(hdr + 20, idxCrc);
    Put64(hdr + 24, fileSize);

    std::ofstream out(outPath, std::ios::binary | std::ios::trunc);
    if (!out) { std::cerr << "cannot create " << outPath << "\n"; return 1; }
    out.write(reinterpret_cast<const char*>(hdr), sizeof(hdr));
    if (!dict.empty()) out.write(reinterpret_cast<const char*>(dict.data()), dict.size());
    out.write(reinterpret_cast<const char*>(index.data()), index.size());
    for (const auto& it : items) {
        out.write(reinterpret_cast<const char*>(it.packed.data()), it.packed.size());
    }
    out.close();
    if (!out) { std::cerr << "write failed\n"; return 1; }

    std::cout << "{\"records\":" << items.size()
              << ",\"dict_bytes\":" << dict.size()
              << ",\"raw_bytes\":" << rawTotal
              << ",\"packed_payload_bytes\":" << packedTotal
              << ",\"file_bytes\":" << fileSize
              << ",\"ratio\":" << (double(rawTotal) / double(fileSize)) << "}\n";
    return 0;
}
