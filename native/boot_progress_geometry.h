// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "fps_meter.h"
namespace eot::nx {
struct BootGeometry {std::array<HudRect,1024> ink{};unsigned count=0;};
inline std::array<std::uint8_t,7> BootGlyph(char c) {
    switch(c) {
    case 'A':return {14,17,17,31,17,17,17};case 'D':return {30,17,17,17,17,17,30};
    case 'E':return {31,16,16,30,16,16,31};case 'G':return {14,17,16,23,17,17,15};
    case 'H':return {17,17,17,31,17,17,17};case 'I':return {14,4,4,4,4,4,14};
    case 'L':return {16,16,16,16,16,16,31};case 'N':return {17,25,25,21,19,19,17};
    case 'M':return {17,27,21,21,17,17,17};
    case 'O':return {14,17,17,17,17,17,14};case 'R':return {30,17,17,30,20,18,17};
    case 'T':return {31,4,4,4,4,4,4};case 'U':return {17,17,17,17,17,17,14};
    default:return HudGlyph(c);
    }
}
inline BootGeometry BuildBootProgress(unsigned width,unsigned height,unsigned rows,std::uint64_t elapsed,std::uint64_t budget) {
    BootGeometry g;if(width<64 || height<64)return g;
    const int scale=std::clamp(int(height/240),1,4),x=std::max(4,(int(width)-20*6*scale)/2),y=int(height)/2-40;
    auto rect=[&](int l,int t,int r,int b){
        l=std::clamp(l,0,int(width));r=std::clamp(r,0,int(width));t=std::clamp(t,0,int(height));b=std::clamp(b,0,int(height));
        if(l<r && t<b && g.count<g.ink.size())g.ink[g.count++]={l,t,r,b};
    };
    auto text=[&](const char* p,int top){for(int n=0;p[n]&&n<36;++n){const auto glyph=BootGlyph(p[n]);
        for(int a=0;a<7;++a)for(int b=0;b<5;++b)if(glyph[a]&(1u<<(4-b)))rect(x+(n*6+b)*scale,top+a*scale,x+(n*6+b+1)*scale,top+(a+1)*scale);
    }};
    text("EDGE OF TIME",y);text("PREPARING SHADERS",y+12*scale);
    char line[36];std::snprintf(line,sizeof(line),"%u LOADED  %llu S",std::min(rows,4096u),static_cast<unsigned long long>(elapsed/1000));text(line,y+24*scale);
    const int bar=20*6*scale;
    rect(x,y+36*scale,x+bar,y+36*scale+2);
    if(budget){const auto fill=static_cast<int>(std::min(elapsed,budget)*bar/budget);rect(x,y+38*scale,x+fill,y+40*scale);}
    return g;
}
}
