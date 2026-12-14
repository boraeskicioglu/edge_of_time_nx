// SPDX-License-Identifier: GPL-3.0-or-later
// Host-only validation harness. SPIRV-Tools is never linked into the Switch NRO.
#include "pixel_specialization.h"
#include <smolv.h>
#include <spirv-tools/libspirv.hpp>
#include <spirv-tools/optimizer.hpp>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>
using U=std::uint32_t;
using Words=std::vector<U>;
Words normalize(const Words& input,U spec0,U spec1) {
 spvtools::Optimizer opt(SPV_ENV_VULKAN_1_2);
 opt.SetMessageConsumer([](spv_message_level_t,const char*,const spv_position_t&,const char* message){std::fprintf(stderr,"SPIRV-Tools: %s\n",message);});
 opt.RegisterPass(spvtools::CreateSetSpecConstantDefaultValuePass(std::unordered_map<U,std::vector<U>>{{0,{spec0}},{1,{spec1}}}));
 opt.RegisterPass(spvtools::CreateFreezeSpecConstantValuePass());
 opt.RegisterPass(spvtools::CreateFoldSpecConstantOpAndCompositePass());
 opt.RegisterPass(spvtools::CreateSimplificationPass());
 opt.RegisterPass(spvtools::CreateCCPPass());
 opt.RegisterPass(spvtools::CreateDeadBranchElimPass());
 opt.RegisterPass(spvtools::CreateAggressiveDCEPass());
 opt.RegisterPass(spvtools::CreateStripDebugInfoPass());
 opt.RegisterPass(spvtools::CreateCompactIdsPass());
 Words output;if(!opt.Run(input.data(),input.size(),&output))return {};return output;
}
Words words(const std::vector<std::uint8_t>& input) {Words out(input.size()/4);std::memcpy(out.data(),input.data(),input.size());return out;}
unsigned instructions(const Words& input){unsigned count=0;for(std::size_t i=5;i<input.size();i+=input[i]>>16)++count;return count;}
std::uint64_t digest(const Words& w){std::uint64_t hash=14695981039346656037ull;for(U x:w)for(unsigned i=0;i<4;++i){hash^=(x>>(i*8))&255;hash*=1099511628211ull;}return hash;}
Words reference(const Words& original,const Words& patched) {
 // Independently replace the selected mask RESULTS by constant zero. This
 // does not change the shared load, the float arithmetic, discard or stores.
 std::unordered_map<U,U> results;
 for(std::size_t i=5;i<patched.size();i+=patched[i]>>16)
  if((patched[i]&65535)==169 && (patched[i]>>16)==6 && patched[i+3]==original[3]+2 && patched[i+4]==original[3]) {
   const auto next=i+6;if(next+5>patched.size() || (patched[next]&65535)!=199 || patched[next+3]!=patched[i+2])return {};
   results.emplace(patched[next+2],patched[i+5]);
  }
 if(results.empty())return {};
 Words out(original.begin(),original.begin()+5);out[3]++;bool inserted=false;U type=0;
 for(std::size_t i=5;i<original.size();i+=original[i]>>16)if((original[i]&65535)==199 && results.contains(original[i+2]))type=original[i+1];
 unsigned replaced=0;
 for(std::size_t i=5;i<original.size();i+=original[i]>>16){
  if(!inserted && (original[i]&65535)==54){out.insert(out.end(),{(4u<<16)|43,type,original[3],0});inserted=true;}
  if((original[i]&65535)==199 && results.contains(original[i+2])) {
   if(results.at(original[i+2])!=original[i+3] || type!=original[i+1])return {};
   out.insert(out.end(),{(4u<<16)|83,type,original[i+2],original[3]});++replaced;
  }else out.insert(out.end(),original.begin()+i,original.begin()+i+(original[i]>>16));
 }
 return replaced==results.size()?out:Words{};
}
bool structure_preserved(const Words& original,const Words& patched) {
 const U bound=original[3];std::unordered_map<U,U> sources;Words restored(patched.begin(),patched.begin()+5);restored[3]=bound;
 for(std::size_t i=5;i<patched.size();i+=patched[i]>>16)
  if((patched[i]&65535)==169 && (patched[i]>>16)==6 && patched[i+2]>=bound+3 && patched[i+3]==bound+2 && patched[i+4]==bound)
   sources[patched[i+2]]=patched[i+5];
 for(std::size_t i=5;i<patched.size();i+=patched[i]>>16) {
  const U n=patched[i]>>16,op=patched[i]&65535;
  if(op==71 && n==4 && patched[i+1]==bound && patched[i+2]==1 && patched[i+3]==1)continue;
  if((op==50 && n==4 && patched[i+2]==bound) || (op==43 && n==4 && patched[i+2]==bound+1) || (op==52 && n==6 && patched[i+2]==bound+2))continue;
  if(op==169 && n==6 && sources.contains(patched[i+2]))continue;
  const auto start=restored.size();restored.insert(restored.end(),patched.begin()+i,patched.begin()+i+n);
  if(op==199 && n==5 && sources.contains(patched[i+3]))restored[start+3]=sources.at(patched[i+3]);
 }
 return !sources.empty() && restored==original;
}
struct Job{std::string hash;unsigned variant;std::uint64_t offset,size;bool fold;};
int main(int argc,char**argv) {
 if(argc!=4)return 2;
 std::ifstream input(argv[1],std::ios::binary|std::ios::ate);if(!input)return 3;
 const auto length=input.tellg();std::vector<std::uint8_t> packed(static_cast<std::size_t>(length));input.seekg(0);input.read(reinterpret_cast<char*>(packed.data()),packed.size());if(!input)return 4;
 const auto destination=std::filesystem::path(argv[3]);std::ifstream slots(argv[2]);
 std::vector<Job> jobs;Job job;while(slots>>job.hash>>job.variant>>job.offset>>job.size>>job.fold)jobs.push_back(job);if(!slots.eof()||jobs.empty())return 5;
 std::ofstream report(destination/"modules.csv");report<<"hash,variant,stage,changed,folded,instructions_before,instructions_after_0,instructions_after_256,control0_fnv64,enabled0_fnv64,control256_fnv64,enabled256_fnv64\n";
 std::mutex mutex;std::atomic<unsigned> index{0},count{0},changed{0},vertices{0},fragments{0},folded{0},failures{0};
 auto work=[&]{
  spvtools::SpirvTools validator(SPV_ENV_VULKAN_1_2);
  validator.SetMessageConsumer([](spv_message_level_t,const char*,const spv_position_t&,const char* message){std::fprintf(stderr,"Validation: %s\n",message);});
  for(;;){const auto ix=index.fetch_add(1);if(ix>=jobs.size() || failures)break;const auto& j=jobs[ix];
   auto fail=[&](const char*why){++failures;std::lock_guard lock(mutex);std::fprintf(stderr,"%s-%u: %s\n",j.hash.c_str(),j.variant,why);};
   if(j.offset>packed.size()||j.size>packed.size()-j.offset){fail("bounds");break;}
   const auto decoded=smolv::GetDecodedBufferSize(packed.data()+j.offset,j.size);if(!decoded||decoded%4){fail("decode length");break;}
   std::vector<std::uint8_t> bytes(decoded);if(!smolv::Decode(packed.data()+j.offset,j.size,bytes.data(),bytes.size())){fail("decode");break;}
   const auto original=words(bytes);U stage=~0u;for(std::size_t i=5;i<original.size();i+=original[i]>>16)if((original[i]&65535)==15)stage=original[i+1];
   const bool patched=eot::nx::SpecializePixelOutput(bytes);const auto modified=words(bytes);
   if(stage==0){++vertices;if(patched||original!=modified){fail("vertex changed");break;}}
   else if(stage==4)++fragments;else {fail("unknown stage");break;}
   U before=0,after[2]{};std::uint64_t hashes[4]{};
   if(patched) {
    ++changed;if(!structure_preserved(original,modified)){fail("other shader instructions changed");break;}
    if(!validator.Validate(modified)){fail("patched Vulkan validation");break;}
    const auto ref=reference(original,modified);if(ref.empty()){fail("reference construction");break;}
    const auto again=bytes;if(eot::nx::SpecializePixelOutput(bytes)||again!=bytes){fail("idempotence");break;}
    if(j.fold) { ++folded; for(U path=0;path<2;++path) {
     const U spec0=path?256u:0u;
     const auto base=normalize(original,spec0,~0u),off=normalize(modified,spec0,~0u);
     if(base.empty()||base!=off){fail("disabled output not byte identical");break;}
     const auto on=normalize(modified,spec0,0),expected=normalize(ref,spec0,~0u);
     if(on.empty()||on!=expected){fail("enabled output differs from independent zero-flag reference");break;}
     if(!validator.Validate(on)){fail("enabled Vulkan validation");break;}
     before=instructions(base);after[path]=instructions(on);hashes[path*2]=digest(base);hashes[path*2+1]=digest(on);
     if(j.hash=="bdf5858ac248e242" && j.variant==3) {
      for(unsigned mode=0;mode<3;++mode){const auto& data=mode==0?base:mode==1?off:on;const auto pathName=destination/(j.hash+"-"+std::to_string(spec0)+(mode==0?"-original.spv":mode==1?"-control.spv":"-optimized.spv"));std::ofstream f(pathName,std::ios::binary);f.write(reinterpret_cast<const char*>(data.data()),data.size()*4);}
     }
    } }
   }else if(original!=modified){fail("fallback changed");break;}
   {std::lock_guard lock(mutex);report<<j.hash<<','<<j.variant<<','<<stage<<','<<patched<<','<<j.fold<<','<<before<<','<<after[0]<<','<<after[1]<<','<<hashes[0]<<','<<hashes[1]<<','<<hashes[2]<<','<<hashes[3]<<'\n';}
   const auto done=++count;if(done%1000==0)std::fprintf(stderr,"Validated %u/%zu variants\n",done,jobs.size());
  }
 };
 std::vector<std::thread> workers;for(unsigned i=0;i<4;++i)workers.emplace_back(work);for(auto&t:workers)t.join();
 if(failures||count!=jobs.size())return 6;
 std::printf("{\"modules\":%u,\"vertices_byte_identical\":%u,\"fragments\":%u,\"patched\":%u,\"structurally_proven_variants\":%u,\"folded_hot_variants\":%u,\"disabled_byte_identical_paths\":%u,\"enabled_independent_reference_identical_paths\":%u}\n",count.load(),vertices.load(),fragments.load(),changed.load(),changed.load(),folded.load(),folded.load()*2,folded.load()*2);
}
