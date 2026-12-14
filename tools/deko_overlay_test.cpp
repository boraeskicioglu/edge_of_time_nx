#include "shader_archive.h"
#include "shader_specialization.h"
#include <fstream>
#include <map>
#include <sstream>
#include <cstdio>
#include <cstring>
using namespace eot::nx::deko;
template<class T>T read(const char* p){T v;std::memcpy(&v,p,sizeof(v));return v;}
uint64_t fnv(const std::string& s){uint64_t h=0xcbf29ce484222325ull;for(unsigned char c:s)h=(h^c)*0x100000001b3ull;return h;}
int main(int argc,char** argv){
 if(argc!=3 && argc!=4)return 2;
 ShaderArchive archive;std::string error;if(!archive.Open(argv[1],error) || !archive.VerifyAll(error))return 3;
 std::map<uint64_t,uint32_t> masks;std::ifstream meta(argv[2]);std::string line;
 while(std::getline(meta,line)){std::istringstream s(line);uint64_t h;uint32_t m;s>>std::hex>>h>>m;if(!s)return 4;masks[h]=m;}
 std::ifstream file(argv[1],std::ios::binary);file.seekg(64);unsigned sources=0,requests=0;
 std::vector<uint8_t> blob,code;
 for(unsigned i=0;i<archive.EntryCount();++i){char e[48];file.read(e,48);if(read<uint32_t>(e))continue;
  const auto hash=read<uint64_t>(e+8);const auto output=static_cast<ShaderOutput>(read<uint32_t>(e+16));
  if(!archive.ContainsShader(hash,output) || !archive.LoadShader(hash,output,blob,error) || !masks.count(hash))return 5;
  auto size=read<uint32_t>(reinterpret_cast<const char*>(blob.data()+8));std::string source(reinterpret_cast<const char*>(blob.data()+16),size);
  bool alpha=source.find("#define SPIRV_CROSS_CONSTANT_ID_0 ")!=std::string::npos;
  bool format=source.find("#define SPIRV_CROSS_CONSTANT_ID_1 ")!=std::string::npos;
  bool early=source.find("#define SPIRV_CROSS_CONSTANT_ID_2 ")!=std::string::npos;
  for(unsigned spec=0;spec<8;++spec)for(unsigned linear=0;linear<2;++linear)for(unsigned depth=0;depth<2;++depth){
   const unsigned canonical=ShaderSpecValue(0,spec,masks.at(hash));std::string defines;
   if(alpha && canonical)defines+="#define SPIRV_CROSS_CONSTANT_ID_0 "+std::to_string(canonical)+"u\n";
   if(format && linear)defines+="#define SPIRV_CROSS_CONSTANT_ID_1 0u\n";
   if(early && depth)defines+="#define SPIRV_CROSS_CONSTANT_ID_2 1u\n";
   if(!defines.empty()){
    std::string expanded=source;expanded.insert(expanded.find('\n')+1,defines);
    if(!archive.LookupCompiled(fnv(expanded),code,error)){std::fprintf(stderr,"missing runtime overlay key %llx/%u/%u/%u: %s\n",static_cast<unsigned long long>(hash),spec,linear,depth,error.c_str());return 6;}
   }++requests;
  }++sources;
 }
 if(archive.ContainsShader(0,ShaderOutput::Trimmed) || sources!=(argc==4?std::stoul(argv[3]):78u))return 7;
 std::printf("PASS: %u overlay shader outputs, %u actual runtime specialization requests, all cached; missing-shader fallback and complete archive CRCs\n",sources,requests);
}
