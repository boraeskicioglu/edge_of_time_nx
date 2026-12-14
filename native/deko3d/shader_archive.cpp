// SPDX-License-Identifier: GPL-3.0-or-later
#include "shader_archive.h"
#include <algorithm>
#include <array>
#include <cstring>
#include <limits>
#include <tuple>
#include <zlib.h>

namespace eot::nx::deko {
namespace {
constexpr uint64_t MaxBlob = 16 * 1024 * 1024;
uint32_t U32(const uint8_t* p) {
    return uint32_t(p[0]) | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24;
}
uint64_t U64(const uint8_t* p) { return U32(p) | uint64_t(U32(p + 4)) << 32; }
bool Fail(std::string& error, const char* message) { error = message; return false; }
uint32_t Crc(const std::vector<uint8_t>& data) {
    return crc32(0, data.data(), static_cast<uInt>(data.size()));
}
}

bool ShaderArchive::Open(const std::string& path, std::string& error) {
    std::lock_guard lock(mutex_);
    // Failed reopen leaves an empty reader, never an old archive under a new name.
    file_.close(); file_.clear(); entries_.clear(); entryCount_ = 0; error.clear();
    std::ifstream input(path, std::ios::binary | std::ios::ate);
    if (!input) return Fail(error, "cannot open shader archive");
    const auto end = input.tellg();
    if (end < std::streampos(64)) return Fail(error, "short archive header");
    const uint64_t size = static_cast<uint64_t>(static_cast<std::streamoff>(end));
    input.seekg(0);
    std::array<uint8_t, 64> header{};
    if (!input.read(reinterpret_cast<char*>(header.data()), header.size())) return Fail(error, "header read failed");
    if (std::memcmp(header.data(), "EOTDKA1\0", 8) || U32(header.data()+8) != 1 ||
        U32(header.data()+12) != 64 || U32(header.data()+20) != 48 ||
        U64(header.data()+24) != 64 || U32(header.data()+52) || U64(header.data()+56))
        return Fail(error, "unsupported archive format");
    const uint32_t count = U32(header.data()+16);
    const uint64_t dataStart = U64(header.data()+32), expectedSize = U64(header.data()+40);
    const uint64_t indexSize = uint64_t(count) * 48;
    if (!count || count > 200000 || expectedSize != size || dataStart != ((64+indexSize+63) & ~uint64_t(63)) || dataStart > size)
        return Fail(error, "invalid archive bounds");
    std::vector<uint8_t> index(static_cast<size_t>(indexSize));
    if (!input.read(reinterpret_cast<char*>(index.data()), index.size()) || Crc(index) != U32(header.data()+48))
        return Fail(error, "index read/checksum failed");
    std::vector<Entry> parsed; parsed.reserve(count);
    for (uint32_t i=0; i<count; ++i) {
        const auto* p = index.data()+uint64_t(i)*48;
        Entry e{U32(p), U32(p+4), U64(p+8), U32(p+16), U64(p+24), U32(p+32), U32(p+36), U32(p+40)};
        if (e.kind > 1 || (e.stage != 0 && e.stage != 4) || e.output > 3 ||
            (e.kind == 1 && e.output != 0) || U32(p+20) || U32(p+44) ||
            !e.packed || !e.raw || e.raw > MaxBlob || e.packed > MaxBlob+65536 ||
            e.offset < dataStart || e.offset > size || e.packed > size-e.offset)
            return Fail(error, "invalid shader record");
        if (!parsed.empty()) {
            const auto& prev = parsed.back();
            if (std::tie(e.kind,e.key,e.output) <= std::tie(prev.kind,prev.key,prev.output))
                return Fail(error, "duplicate or unsorted shader key");
        }
        parsed.push_back(e);
    }
    // Bounds checks alone do not reject overlapping records.
    std::vector<const Entry*> byOffset; byOffset.reserve(count);
    for (const auto& e : parsed) byOffset.push_back(&e);
    std::sort(byOffset.begin(),byOffset.end(),[](const Entry* a,const Entry* b){return a->offset<b->offset;});
    uint64_t next=dataStart;
    for (const auto* e : byOffset) {
        if (e->offset != next) return Fail(error, "overlapping or noncontiguous shader payloads");
        next += e->packed;
    }
    if (next != size) return Fail(error, "unindexed archive data");
    entries_=std::move(parsed); file_=std::move(input); entryCount_=count;
    return true;
}

bool ShaderArchive::ContainsShader(uint64_t hash, ShaderOutput output) const {
    // The immutable index is published once by Open before worker threads run.
    const auto wanted=std::make_tuple(0u,hash,static_cast<uint32_t>(output));
    const auto it=std::lower_bound(entries_.begin(),entries_.end(),wanted,[](const Entry& e,const auto& key){
        return std::tie(e.kind,e.key,e.output)<key;
    });
    return it!=entries_.end() && std::tie(it->kind,it->key,it->output)==wanted;
}

bool ShaderArchive::Load(const Entry& e, std::vector<uint8_t>& data, std::string& error) {
    std::vector<uint8_t> packed(e.packed), raw(e.raw);
    file_.clear(); file_.seekg(static_cast<std::streamoff>(e.offset));
    if (!file_.read(reinterpret_cast<char*>(packed.data()),packed.size())) return Fail(error,"shader payload read failed");
    uLongf rawSize=e.raw; uLong packedSize=e.packed;
    if (uncompress2(raw.data(),&rawSize,packed.data(),&packedSize) != Z_OK ||
        rawSize != e.raw || packedSize != e.packed || Crc(raw) != e.crc)
        return Fail(error,"shader decompression/checksum failed");
    if (e.kind == 0) {
        if (raw.size()<16 || std::memcmp(raw.data(),"BDK3",4) || U32(raw.data()+4)!=e.stage)
            return Fail(error,"invalid BDK3 shader header");
        const uint32_t glsl=U32(raw.data()+8), dksh=U32(raw.data()+12);
        if (glsl<9 || dksh<24 || uint64_t(16)+glsl+dksh != raw.size() ||
            std::memcmp(raw.data()+16,"#version ",9) || std::memcmp(raw.data()+16+glsl,"DKSH",4))
            return Fail(error,"invalid BDK3 shader lengths/content");
    } else if (raw.size()<24 || std::memcmp(raw.data(),"DKSH",4)) {
        return Fail(error,"invalid cached DKSH");
    }
    data.swap(raw); error.clear(); return true;
}

bool ShaderArchive::Find(uint32_t kind,uint64_t key,uint32_t output,std::vector<uint8_t>& data,std::string& error) {
    std::lock_guard lock(mutex_);
    const auto wanted=std::tuple(kind,key,output);
    const auto it=std::lower_bound(entries_.begin(),entries_.end(),wanted,
        [](const Entry& e,const auto& value){return std::tie(e.kind,e.key,e.output)<value;});
    if (it==entries_.end() || std::tie(it->kind,it->key,it->output)!=wanted)
        return Fail(error,"shader key/output variant absent");
    return Load(*it,data,error);
}

bool ShaderArchive::LoadShader(uint64_t key,ShaderOutput output,std::vector<uint8_t>& data,std::string& error) {
    return Find(0,key,static_cast<uint32_t>(output),data,error);
}
bool ShaderArchive::LookupCompiled(uint64_t key,std::vector<uint8_t>& data,std::string& error) {
    return Find(1,key,0,data,error);
}
bool ShaderArchive::VerifyAll(std::string& error) {
    std::lock_guard lock(mutex_);
    if (!file_.is_open()) return Fail(error,"shader archive not open");
    std::vector<uint8_t> data;
    for (const auto& entry : entries_) if (!Load(entry,data,error)) return false;
    return true;
}
}
