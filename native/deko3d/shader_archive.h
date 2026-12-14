// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
#include <fstream>
#include <mutex>
#include <string>
#include <vector>

namespace eot::nx::deko {
// Values deliberately match EOT's VsVariant. Missing variants fail; no fallback
// to Trimmed is safe for a different vertex/fragment interface.
enum class ShaderOutput : uint32_t { Trimmed, Full, PositionOnly, Velocity };

class ShaderArchive {
public:
    // Only the index is resident. Loads own their result; no global decoded GLSL
    // cache or unbounded source retention is introduced by this reader.
    bool Open(const std::string& path, std::string& error);
    bool LoadShader(uint64_t guestHash, ShaderOutput output,
                    std::vector<uint8_t>& blob, std::string& error);
    bool ContainsShader(uint64_t guestHash, ShaderOutput output) const;
    // Compatible with SetDeko3DShaderCache's lookup callback. The key is the
    // backend's FNV-1a hash of its exact specialization-expanded GLSL source.
    bool LookupCompiled(uint64_t sourceHash, std::vector<uint8_t>& dksh, std::string& error);
    uint32_t EntryCount() const { return entryCount_; } // after Open, before concurrent use
    uint64_t IndexBytes() const { return uint64_t(entryCount_) * 48; }
    // Host audit: decompress and check every record, without retaining them.
    bool VerifyAll(std::string& error);

private:
    struct Entry {
        uint32_t kind, stage;
        uint64_t key;
        uint32_t output;
        uint64_t offset;
        uint32_t packed, raw, crc;
    };
    bool Load(const Entry& entry, std::vector<uint8_t>& data, std::string& error);
    bool Find(uint32_t kind, uint64_t key, uint32_t output,
              std::vector<uint8_t>& data, std::string& error);
    std::ifstream file_;
    std::vector<Entry> entries_;
    std::mutex mutex_;
    uint32_t entryCount_ = 0;
};
}
