// SPDX-License-Identifier: GPL-3.0-or-later
#include "shared_abi.h"
#include <cstdio>
using namespace eot::nx::deko;
int main(){
    unsigned count=0;
    for(unsigned sampler=0;sampler<4096;++sampler){
        SharedWords source{},out{};
        for(unsigned i=0;i<236;++i)source[i]=0x93648ac1u^(i*0x1020304u);
        for(unsigned i=0;i<64;++i)source[i]=(i*16381u)&0xfffffu;
        for(unsigned i=0;i<16;++i)source[64+i]=(sampler+i)&4095;
        const auto before=source;
        if(!PackSharedWords(source,out)||source!=before)return 1;
        for(unsigned i=0;i<236;++i){
            const auto expected=i>=64&&i<80?source[i]*1048576u:source[i];
            if(out[i]!=expected)return 2;
        }
        for(unsigned slot=0;slot<16;++slot)for(unsigned type=0;type<4;++type){
            const auto handle=(out[type*16+slot]&0xfffffu)|(out[64+slot]&0xfff00000u);
            if((handle&0xfffffu)!=source[type*16+slot]||(handle>>20)!=source[64+slot])return 3;
        }
        ++count;
    }
    for(unsigned bad=0;bad<80;++bad){
        SharedWords source{},out{};out.fill(0xaabbeeffu);auto before=out;
        source[bad]=bad<64?0x100000u:4096u;
        if(PackSharedWords(source,out)||out!=before)return 4;
        ++count;
    }
    std::printf("PASS: %u shared ABI cases; four texture types, nonzero samplers, untouched booleans/loops/transforms, transactional rejects\n",count);
}
