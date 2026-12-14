// SPDX-License-Identifier: GPL-3.0-or-later
#include "zstd_dksh_cache.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

int main(int argc, char** argv) {
    if (argc < 3) {
        std::cerr << "Usage: zstd_dksh_cache_test <packed.bdkz> <manifest.tsv> [live.bdkc]\n";
        return 2;
    }
    eot::nx::deko::ZstdDkshCache cache;
    std::string err;
    if (!cache.OpenPacked(argv[1], err)) {
        std::cerr << "OpenPacked failed: " << err << "\n";
        return 1;
    }
    std::ifstream mf(argv[2]);
    std::string line;
    size_t checked = 0;
    while (std::getline(mf, line)) {
        if (line.empty()) continue;
        const size_t tab = line.find('\t');
        const uint64_t key = std::stoull(line.substr(0, tab), nullptr, 16);
        const std::string path = line.substr(tab + 1);
        std::ifstream f(path, std::ios::binary | std::ios::ate);
        const auto sz = f.tellg();
        std::vector<uint8_t> expected(static_cast<size_t>(sz));
        f.seekg(0);
        f.read(reinterpret_cast<char*>(expected.data()), sz);
        std::vector<uint8_t> got;
        if (!cache.Contains(key) || !cache.Lookup(key, got) || got != expected) {
            std::cerr << "Mismatch on key " << std::hex << key << "\n";
            return 1;
        }
        ++checked;
    }
    const uint32_t dictBytes = cache.DictBytes();
    const uint64_t unpackedBytes = cache.UnpackedBytes();
    if (argc >= 4) {
        const std::string livePath = argv[3];
        std::remove(livePath.c_str());
        if (!cache.OpenLive(livePath, err)) {
            std::cerr << "OpenLive create failed: " << err << "\n";
            return 1;
        }
        std::vector<uint8_t> fake(128, 0x42);
        std::memcpy(fake.data(), "DKSH", 4);
        const uint64_t fakeKey = 0x123456789abcdef0ull;
        cache.StoreLive(fakeKey, fake);
        std::vector<uint8_t> got;
        if (!cache.Contains(fakeKey) || !cache.Lookup(fakeKey, got) || got != fake) {
            std::cerr << "Live lookup failed\n";
            return 1;
        }
        cache.Close();
        // Reopen live cache and verify persistence
        if (!cache.OpenLive(livePath, err)) {
            std::cerr << "OpenLive reopen failed: " << err << "\n";
            return 1;
        }
        got.clear();
        if (!cache.Contains(fakeKey) || !cache.Lookup(fakeKey, got) || got != fake) {
            std::cerr << "Live reopen lookup failed\n";
            return 1;
        }
        cache.Close();
        std::remove(livePath.c_str());
    }
    std::cout << "PASS: verified " << checked << " zstd-dictionary DKSH records ("
              << unpackedBytes << " bytes unpacked, dict=" << dictBytes
              << " bytes) + live SD cache persistence\n";
    return 0;
}
