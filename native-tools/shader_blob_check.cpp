// SPDX-License-Identifier: GPL-3.0-or-later
#include <smolv.h>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <filesystem>
#include <map>
#include <string_view>
#include <xxhash.h>
#include <iostream>
#include <iterator>
#include <vector>
int main(int argc, char** argv) {
    if (argc >= 3 && std::string_view(argv[1]) == "--list-inputs") {
        std::cout << "["; bool first = true;
        for (int dir = 2; dir < argc; ++dir) {
            for (const auto& f : std::filesystem::directory_iterator(argv[dir])) {
                if (!f.is_regular_file() || f.path().extension() != ".bin") return 11;
                std::ifstream file(f.path(), std::ios::binary);
                std::vector<char> data((std::istreambuf_iterator<char>(file)), {});
                if (!file || data.size() < 36 || data[0] != 0x10 || data[1] != 0x2a || data[2] != 0x11) return 12;
                if (!first) std::cout << ",";
                std::cout << "{\"hash\":\"" << std::hex << XXH3_64bits(data.data(), data.size()) << std::dec
                    << "\",\"stage\":" << (data[3] ? 0 : 4) << ",\"path\":\"" << f.path().generic_string() << "\"}";
                first = false;
            }
        }
        std::cout << "]\n"; return first ? 14 : 0;
    }
    if (argc == 4 && std::string_view(argv[1]) == "--decode") {
        std::ifstream file(argv[2], std::ios::binary);
        std::vector<char> data((std::istreambuf_iterator<char>(file)), {});
        const size_t size = smolv::GetDecodedBufferSize(data.data(), data.size());
        if (!file || size < 20 || size > 64 * 1024 * 1024) return 4;
        std::vector<char> decoded(size);
        if (!smolv::Decode(data.data(), data.size(), decoded.data(), size)) return 5;
        std::ofstream out(argv[3], std::ios::binary);
        out.write(decoded.data(), decoded.size()); return out ? 0 : 3;
    }

    if (argc == 4 && std::string_view(argv[1]) == "--hash-inputs") {
        std::map<uint64_t, unsigned> entries;
        for (int dir = 2; dir < 4; ++dir) {
            for (const auto& f : std::filesystem::directory_iterator(argv[dir])) {
                if (!f.is_regular_file() || f.path().extension() != ".bin") return 11;
                std::ifstream file(f.path(), std::ios::binary);
                std::vector<char> data((std::istreambuf_iterator<char>(file)), {});
                if (!file || data.size() < 36 || data[0] != 0x10 || data[1] != 0x2a || data[2] != 0x11) return 12;
                const unsigned stage = data[3] ? 0 : 4;
                const uint64_t hash = XXH3_64bits(data.data(), data.size());
                if (!entries.emplace(hash, stage).second) return 13;
            }
        }
        std::cout << "{";
        bool first = true;
        for (const auto& [hash, stage] : entries) {
            if (!first) std::cout << ",";
            std::cout << "\"" << std::hex << hash << std::dec << "\":" << stage;
            first = false;
        }
        std::cout << "}\n";
        return entries.empty() ? 14 : 0;
    }
    if (argc != 3) return 2;
    std::ifstream input(argv[1], std::ios::binary);
    std::vector<char> bytes((std::istreambuf_iterator<char>(input)), {});
    std::ifstream slots(argv[2]);
    if (!input || !slots) return 2;
    size_t offset, length, count = 0;
    unsigned stage;
    while (slots >> offset >> length >> stage) {
        if (offset > bytes.size() || length > bytes.size() - offset || !length) return 3;
        const size_t decoded = smolv::GetDecodedBufferSize(bytes.data() + offset, length);
        if (decoded < 20 || decoded % 4 || decoded > 64 * 1024 * 1024) return 4;
        std::vector<uint32_t> words(decoded / 4);
        if (!smolv::Decode(bytes.data() + offset, length, words.data(), decoded)) return 5;
        if (words[0] != 0x07230203 || words[1] < 0x00010000 || words[1] > 0x00010600) return 6;
        bool entry = false;
        for (size_t i = 5; i < words.size();) {
            const size_t n = words[i] >> 16;
            const unsigned op = words[i] & 0xffff;
            if (!n || n > words.size() - i) return 7;
            if (op == 15) {
                if (n < 4 || words[i + 1] != stage) return 8;
                entry = true;
            }
            i += n;
        }
        if (!entry) return 9;
        ++count;
    }
    if (!slots.eof() || !count) return 10;
    std::cout << "PASS: " << count << " SMOL-V blobs decoded; SPIR-V instruction bounds and shader stages valid\n";
}
