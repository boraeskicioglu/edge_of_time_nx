// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
namespace eot::nx {
class FpsMeter {
 std::uint64_t start_=0,last_=0;std::uint32_t intervals_=0;int tenths_=-1;double tick_ms_=0;bool started_=false;
public:
 void Reset(){*this={};}
 void Presented(std::uint64_t tick,double tick_ms,bool success){
  if(!success||!std::isfinite(tick_ms)||tick_ms<=0){Reset();return;}
  if(!started_||tick_ms_!=tick_ms||tick<=last_||double(tick-last_)*tick_ms>2000){
   Reset();started_=true;start_=last_=tick;tick_ms_=tick_ms;return;
  }
  last_=tick;++intervals_;
  const double elapsed=double(tick-start_)*tick_ms;
  if(elapsed>=500){tenths_=std::clamp(int(std::lround(double(intervals_)*10000/elapsed)),0,9999);start_=tick;intervals_=0;}
 }
 int Tenths(std::uint64_t tick,double tick_ms)const{
  return started_&&tick>=last_&&tick_ms==tick_ms_&&double(tick-last_)*tick_ms<=2000?tenths_:-1;
 }
};
struct HudRect{std::int32_t left,top,right,bottom;};
struct HudGeometry{HudRect background{};std::array<HudRect,168> ink{};std::uint32_t count=0;std::array<char,9> text{};};
inline std::array<std::uint8_t,7> HudGlyph(char c){
 static constexpr std::array<std::array<std::uint8_t,7>,10> numbers{{
  {{14,17,19,21,25,17,14}},{{4,12,4,4,4,4,14}},{{14,17,1,2,4,8,31}},{{30,1,1,14,1,1,30}},{{2,6,10,18,31,2,2}},
  {{31,16,16,30,1,1,30}},{{14,16,16,30,17,17,14}},{{31,1,2,4,8,8,8}},{{14,17,17,14,17,17,14}},{{14,17,17,15,1,1,14}}
 }};
 if(c>='0'&&c<='9')return numbers[c-'0'];
 switch(c){case 'F':return {31,16,16,30,16,16,16};case 'P':return {30,17,17,30,16,16,16};
 case 'S':return {15,16,16,14,1,1,30};case '.':return {0,0,0,0,0,6,6};case '-':return {0,0,0,31,0,0,0};default:return {};}
}
inline HudGeometry BuildFpsHud(std::uint32_t width,std::uint32_t height,int tenths){
 HudGeometry hud;
 if(tenths<0)std::snprintf(hud.text.data(),hud.text.size(),"FPS --.-");
 else{tenths=std::clamp(tenths,0,9999);std::snprintf(hud.text.data(),hud.text.size(),tenths>=1000?"FPS%03d.%d":"FPS %02d.%d",tenths/10,tenths%10);}
 const int scale=std::clamp(int(height/240),1,4),x0=12,y0=12,pad=4;
 auto rect=[&](int x,int y,int w,int h){return HudRect{x,y,std::min(x+w,int(width)),std::min(y+h,int(height))};};
 hud.background=rect(x0,y0,8*6*scale-scale+2*pad,7*scale+2*pad);
 for(int glyph=0;glyph<8;++glyph){auto rows=HudGlyph(hud.text[glyph]);
  for(int row=0;row<7;++row)for(int col=0;col<5;){
   if(!(rows[row]&(1u<<(4-col)))){++col;continue;}
   int end=col+1;while(end<5&&(rows[row]&(1u<<(4-end))))++end;
   auto ink=rect(x0+pad+(glyph*6+col)*scale,y0+pad+row*scale,(end-col)*scale,scale);
   if(ink.right>ink.left&&ink.bottom>ink.top)hud.ink[hud.count++]=ink;col=end;
  }
 }
 return hud;
}
}
