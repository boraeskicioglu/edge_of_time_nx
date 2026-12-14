// SPDX-License-Identifier: GPL-3.0-or-later
// Decode every cache variant and check descriptor-array compatibility with both heaps.
#include <smolv.h>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <vector>
#include <unordered_map>
#include <cstring>
struct Array{bool runtime;uint32_t length;};
int main(int argc,char**argv){
 if(argc!=3)return 2;std::ifstream input(argv[1],std::ios::binary|std::ios::ate);if(!input)return 3;
 const auto bytes=input.tellg();std::vector<uint8_t>packed(size_t(bytes),uint8_t(0));input.seekg(0);input.read(reinterpret_cast<char*>(packed.data()),packed.size());if(!input)return 4;
 std::ifstream slots(argv[2]);uint64_t offset,size;unsigned modules=0,runtimeArrays=0,staticArrays=0,heapVariables=0;uint32_t maxTexture=0,maxSampler=0;
 while(slots>>offset>>size){
  if(offset>packed.size()||size>packed.size()-offset)return 5;
  const auto decoded=smolv::GetDecodedBufferSize(packed.data()+offset,size);if(!decoded||decoded%4)return 6;
  std::vector<uint32_t>w(decoded/4);if(!smolv::Decode(packed.data()+offset,size,w.data(),decoded))return 7;
  std::unordered_map<uint32_t,uint32_t> pointers,constants,sets,bindings,types;std::unordered_map<uint32_t,Array>arrays;
  std::vector<std::pair<uint32_t,uint32_t>>variables;
  for(size_t i=5;i<w.size();){const auto n=w[i]>>16,op=w[i]&65535;if(!n||i+n>w.size())return 8;const auto*p=w.data()+i+1;
   if(op==32&&n==4)pointers[p[0]]=p[2];
   if(op==43&&n>=4)constants[p[1]]=p[2];
   if(op==28&&n==4)arrays[p[0]]={false,p[2]};
   if(op==29&&n==3)arrays[p[0]]={true,0};
   if(op>=25&&op<=27&&n>=2)types[p[0]]=op;
   if(op==71&&n==4){if(p[1]==34)sets[p[0]]=p[2];if(p[1]==33)bindings[p[0]]=p[2];}
   if(op==59&&n>=4&&p[2]==0)variables.emplace_back(p[1],p[0]);i+=n;
  }
  for(auto[id,type]:variables){auto set=sets.find(id);if(set==sets.end()||set->second>4)continue;
   if(!bindings.contains(id)||bindings[id]!=0||!pointers.contains(type))return 9;
   ++heapVariables;const auto pointee=pointers[type];uint32_t count=1;
   if(arrays.contains(pointee)){
    auto a=arrays[pointee];if(a.runtime){++runtimeArrays;continue;}
    if(!constants.contains(a.length))return 10;count=constants[a.length];++staticArrays;
   }else if(!types.contains(pointee))return 11;
   const bool sampler=set->second==3;const auto capacity=sampler?512u:16384u;
   if(count>capacity){std::fprintf(stderr,"Descriptor incompatibility: module %u set %u count %u capacity %u\n",modules,set->second,count,capacity);return 12;}
   auto&maximum=sampler?maxSampler:maxTexture;if(count>maximum)maximum=count;
  }
  ++modules;
 }
 if(!slots.eof()||!modules||!heapVariables)return 13;
 std::printf("{\"modules\":%u,\"heap_variables\":%u,\"runtime_arrays\":%u,\"fixed_arrays\":%u,\"largest_fixed_texture_array\":%u,\"largest_fixed_sampler_array\":%u,\"compact_capacity\":16384,\"status\":\"PASS\"}\n",modules,heapVariables,runtimeArrays,staticArrays,maxTexture,maxSampler);
}
