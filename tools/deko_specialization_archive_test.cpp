// Verify canonicalization against every real shader, every output interface,
// every pipeline bit combination and the actual packaged DKSH cache keys.
#include "shader_archive.h"
#include "shader_specialization.h"
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <cstdio>
#include <cstring>
#include <cstdlib>
using namespace eot::nx::deko;
template<class T> T read(const char* p){T v;std::memcpy(&v,p,sizeof(v));return v;}
uint64_t fnv(const std::string& s){uint64_t h=0xcbf29ce484222325ull;for(unsigned char c:s)h=(h^c)*0x100000001b3ull;return h;}
int main(int argc,char** argv){
 if(argc!=3)return 2;
 std::map<uint64_t,uint32_t> masks;std::ifstream meta(argv[2]);std::string line;
 while(std::getline(meta,line)){std::istringstream s(line);uint64_t hash;uint32_t mask;s>>std::hex>>hash>>mask;if(!s || mask>7)return 3;masks[hash]=mask;}
 ShaderArchive archive;std::string error;if(!archive.Open(argv[1],error)){std::fprintf(stderr,"%s\n",error.c_str());return 4;}
 std::ifstream file(argv[1],std::ios::binary);file.seekg(64);std::vector<std::pair<uint64_t,uint32_t>> shaders;
 for(uint32_t i=0;i<archive.EntryCount();++i){char entry[48];file.read(entry,48);if(read<uint32_t>(entry)==0)shaders.emplace_back(read<uint64_t>(entry+8),read<uint32_t>(entry+16));}
 uint64_t sources=0,requests=0,cacheKeys=0,uses=0,normalized=0;std::vector<uint8_t> blob,code;
 for(auto [hash,output]:shaders){
  if(!masks.count(hash) || !archive.LoadShader(hash,static_cast<ShaderOutput>(output),blob,error))return 5;
  const uint32_t mask=masks.at(hash),size=read<uint32_t>(reinterpret_cast<const char*>(blob.data()+8));
  std::string source(reinterpret_cast<const char*>(blob.data()+16),size);
  // Prove that masking does not discard an observed use of an ID-0 bit.
  const std::string token="g_SpecConstants";size_t at=0;bool declared=false;
  while((at=source.find(token,at))!=std::string::npos){at+=token.size();size_t p=source.find_first_not_of(" \t",at);
   const std::string declaration="= SPIRV_CROSS_CONSTANT_ID_0;";
   if(source.compare(p,declaration.size(),declaration)==0){declared=true;continue;}
   if(source[p]!='&'){std::fprintf(stderr,"unexpected use %016llx output%u: %.60s\n",static_cast<unsigned long long>(hash),output,source.c_str()+p);return 6;}
   p=source.find_first_not_of(" \t",p+1);char* end=nullptr;const auto bits=std::strtoul(source.c_str()+p,&end,0);
   if(end==source.c_str()+p || *end!='u' || (bits&~mask))return 7;
   ++uses;
  }
  std::set<uint32_t> checked;
  for(uint32_t value=0;value<8;++value){
   const uint32_t canonical=ShaderSpecValue(0,value,mask);++requests;normalized+=value!=canonical;
   if(ShaderSpecValue(1,value,mask)!=value || ShaderSpecValue(0,value,UINT32_MAX)!=value)return 8;
   if(!declared || canonical==0 || !checked.insert(canonical).second)continue;
   std::string expanded=source;expanded.insert(expanded.find('\n')+1,"#define SPIRV_CROSS_CONSTANT_ID_0 "+std::to_string(canonical)+"u\n");
   if(!archive.LookupCompiled(fnv(expanded),code,error)){std::fprintf(stderr,"missing canonical key %016llx output%u value%u: %s\n",static_cast<unsigned long long>(hash),output,canonical,error.c_str());return 9;}
   ++cacheKeys;
  }++sources;
 }
 if(sources!=35006 || requests!=280048 || !normalized || !cacheKeys || !uses)return 10;
 std::printf("PASS: %llu actual sources, %llu pipeline requests, %llu normalized, %llu bit uses, %llu canonical archive hits; helpers and other IDs unchanged\n",
  static_cast<unsigned long long>(sources),static_cast<unsigned long long>(requests),static_cast<unsigned long long>(normalized),static_cast<unsigned long long>(uses),static_cast<unsigned long long>(cacheKeys));
}
