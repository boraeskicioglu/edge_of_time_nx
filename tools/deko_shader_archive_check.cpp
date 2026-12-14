// SPDX-License-Identifier: GPL-3.0-or-later
#include "shader_archive.h"
#include <cstdio>
#include <fstream>
#include <string>

int main(int argc,char** argv) {
    if (argc<2) return 2;
    eot::nx::deko::ShaderArchive archive;
    std::string error;
    if (!archive.Open(argv[1],error)) {std::fprintf(stderr,"%s\n",error.c_str());return 1;}
    if (argc==6) {
        std::vector<uint8_t> data{1,2,3};
        const auto key=std::stoull(argv[3],nullptr,16);
        const bool ok=std::string(argv[2])=="blob"
            ?archive.LoadShader(key,static_cast<eot::nx::deko::ShaderOutput>(std::stoul(argv[4])),data,error)
            :archive.LookupCompiled(key,data,error);
        if (!ok) {
            if (data!=std::vector<uint8_t>({1,2,3})) return 3;
            std::fprintf(stderr,"%s\n",error.c_str());return 1;
        }
        std::ofstream out(argv[5],std::ios::binary);out.write(reinterpret_cast<const char*>(data.data()),data.size());
        return out?0:1;
    }
    if (!archive.VerifyAll(error)) {std::fprintf(stderr,"%s\n",error.c_str());return 1;}
    std::printf("{\"result\":\"PASS\",\"records\":%u,\"index_bytes\":%llu}\n",archive.EntryCount(),
        static_cast<unsigned long long>(archive.IndexBytes()));
}
