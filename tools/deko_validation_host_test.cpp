// SPDX-License-Identifier: GPL-3.0-or-later
// Check the exact source/bytes embedded into the NRO, with resident UAM as on
// its compile worker, after other compiles and on a second pass.
#include <uam_api.h>
#include "validation_shaders.h"
#include <cstdio>
#include <cstring>
#include <string>
int main(){
    uam::setBanjoFlags(1471);uam::init(true);unsigned count=0;
    for(unsigned pass=0;pass<2;++pass)for(auto&s:validationShaders){
        unsigned header[4];std::memcpy(header,s.blob,16);
        if(header[0]!=0x334b4442||16+header[2]!=s.size)return 2;
        std::string source(reinterpret_cast<const char*>(s.blob+16),header[2]);
        auto result=uam::compile(header[1]==0?uam::Stage::Vertex:uam::Stage::Fragment,source.c_str());
        if(!result.ok||!result.log.empty()||result.dksh.size()!=s.expectedSize||std::memcmp(result.dksh.data(),s.expected,s.expectedSize)){
            std::printf("FAIL pass=%u shader=%s %s\n",pass,s.name,result.log.c_str());return 1;
        }
        ++count;
    }
    uam::shutdown();std::printf("PASS: %u exact embedded-shader resident compiler comparisons; flags=1471\n",count);
}
