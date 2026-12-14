// SPDX-License-Identifier: GPL-3.0-or-later
#include "pixel_specialization.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>
int main(int argc,char**argv) {
 using namespace eot::nx;
 using F=plume::RenderFormat;
 unsigned cases=0;
 for (unsigned f=0;f<=static_cast<unsigned>(F::D32_FLOAT_S8_UINT);++f) {
  const auto format=static_cast<F>(f);
  const bool eligible=format==F::R16G16B16A16_FLOAT || format==F::R16G16_FLOAT || format==F::R32_FLOAT || format==F::R32G32_FLOAT;
  for (bool enabled:{false,true}) for(unsigned count:{0u,1u,4u}) {
   assert((PixelOutputConstant(format,count,enabled)==0)==(eligible&&count&&enabled));++cases;
  }
 }
 assert(PixelOutputConstant(F::R16G16B16A16_FLOAT,1,true,0x00ffffffu)==0);++cases;
 for(auto flags:{0x40000000u,0x80000000u,0xffffffffu}) {
  assert(PixelOutputConstant(F::R16G16B16A16_FLOAT,1,true,flags)==0xffffffffu);++cases;
 }
 if (argc==4 && std::string(argv[1])=="--patch") {
  std::ifstream file(argv[2],std::ios::binary);if (!file)return 2;
  std::vector<std::uint8_t> data((std::istreambuf_iterator<char>(file)),{});
  const bool changed=SpecializePixelOutput(data);
  std::ofstream output(argv[3],std::ios::binary);output.write(reinterpret_cast<char*>(data.data()),data.size());
  if (!output)return 3;
  std::printf("%s\n",changed?"PATCHED":"UNCHANGED");return 0;
 }
 if(argc!=2)return 4;
 std::ifstream file(argv[1],std::ios::binary);std::vector<std::uint8_t> original((std::istreambuf_iterator<char>(file)),{});
 assert(!original.empty());auto data=original;
 for(bool pixel:{false,true})for(bool enabled:{false,true}) {
  data=original;const bool changed=PrepareGuestShader(data,pixel,enabled);
  assert(changed==(pixel&&enabled));assert((data==original)==!changed);++cases;
 }
 data=original;
 assert(SpecializePixelOutput(data));++cases;
 const auto patched=data;assert(!SpecializePixelOutput(data)&&data==patched);++cases; // SpecId1 collision.
 for(unsigned byte:{0u,1u,2u,3u,16u,17u,18u,19u}) {
  data=original;data[byte]^=0xff;const auto before=data;
  assert(!SpecializePixelOutput(data)&&data==before);++cases;
 }
 for(std::size_t i=0;i<original.size();++i) {
  data.assign(original.begin(),original.begin()+i);
  const auto before=data;
  // Partial instructions and non-word-aligned lengths must never be patched.
  if(i%4 || i<20) {assert(!SpecializePixelOutput(data)&&data==before);++cases;}
 }
 auto mutate=[&](unsigned opcode,unsigned operand,std::uint32_t oldValue,std::uint32_t newValue){
  data=original;auto*words=reinterpret_cast<std::uint32_t*>(data.data());bool found=false;
  for(std::size_t i=5;i<data.size()/4;i+=words[i]>>16)
   if((words[i]&65535)==opcode && (words[i]>>16)>operand && words[i+operand]==oldValue) {words[i+operand]=newValue;found=true;}
  assert(found);const auto before=data;assert(!SpecializePixelOutput(data)&&data==before);++cases;
 };
 mutate(15,1,4,0); // Vertex shader must remain byte-identical.
 mutate(43,3,396,400); // Different physical byte address.
 mutate(71,3,5,4); // Different uniform descriptor set.
 // Remove BOTH valid dataflow alternatives, rather than either of the above,
 // when testing a shader with its UBO fallback still present.
 std::printf("PASS: %u format/gate/invalid-input cases\n",cases);
}
