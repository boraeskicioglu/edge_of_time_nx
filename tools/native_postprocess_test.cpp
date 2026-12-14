// SPDX-License-Identifier: GPL-3.0-or-later
#include "postprocess_specialization.h"
#include <cassert>
#include <cstring>
#include <fstream>
#include <iostream>
#include <iterator>
#include <random>
using namespace eot::nx;
int main(int argc,char** argv){
    unsigned tests=0;
    for(std::uint32_t word=0;word<=kPostprocessFlags;++word){
        auto spec=PostprocessSpec(kPostprocessShader,word,true);
        assert((spec&kPostprocessEnable) && ((spec>>16)&kPostprocessFlags)==word);
        for(unsigned bit=0;bit<13;++bit){assert(((spec>>(16+bit))&1)==((word>>bit)&1));++tests;}
        assert(PostprocessSpec(kPostprocessShader,word,false)==0);++tests;
        assert(PostprocessSpec(0,word,true)==0);++tests;
    }
    std::mt19937 random(0x37);
    for(unsigned i=0;i<10000;++i){
        const std::uint32_t word=random();auto spec=PostprocessSpec(kPostprocessShader,word,true);
        assert(((spec>>16)&kPostprocessFlags)==(word&kPostprocessFlags));
        assert(!(spec&~kPostprocessSpecMask));++tests;
    }
    assert(PostprocessMask(0,true)==0 && PostprocessMask(kPostprocessShader,false)==0);
    assert(PostprocessMask(kPostprocessShader,true)==kPostprocessSpecMask);tests+=3;
    if(argc!=3)return 2;
    std::ifstream in(argv[1],std::ios::binary);
    std::vector<std::uint8_t> original((std::istreambuf_iterator<char>(in)),{});assert(in && original.size()>20);
    for(bool pixel:{false,true})for(bool enabled:{false,true})for(auto hash:{0ull,kPostprocessShader}){
        auto bytes=original;const bool result=PreparePostprocessShader(bytes,pixel,hash,enabled);
        assert(result==(pixel&&enabled&&hash==kPostprocessShader));
        if(!result)assert(bytes==original);++tests;
    }
    for(unsigned n=0;n<20;++n){std::vector<std::uint8_t> bytes(n,0),copy=bytes;assert(!SpecializePostprocess(bytes)&&bytes==copy);++tests;}
    auto bad=original;bad[0]=0;auto copy=bad;assert(!SpecializePostprocess(bad)&&bad==copy);++tests;
    bad=original;std::uint32_t zero=0;std::memcpy(bad.data()+20,&zero,4);copy=bad;assert(!SpecializePostprocess(bad)&&bad==copy);++tests;
    auto bytes=original;assert(PreparePostprocessShader(bytes,true,kPostprocessShader,true));++tests;
    copy=bytes;assert(!SpecializePostprocess(bytes)&&bytes==copy);++tests;
    std::ofstream out(argv[2],std::ios::binary);out.write(reinterpret_cast<const char*>(bytes.data()),bytes.size());assert(out);
    std::cout<<"PASS: "<<tests<<" cases; all 8192 effect words, high-bit isolation, exact off path, malformed inputs, idempotence\n";
}
