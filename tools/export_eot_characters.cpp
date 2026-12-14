#include "Resource/RZHAnim.h"
#include "Resource/RZGeometrySkin.h"
#include <nlohmann/json.hpp>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <set>
using json = nlohmann::json;
namespace fs = std::filesystem;
std::string hex(uint32_t n) { std::ostringstream s; s<<std::hex<<std::setfill('0')<<std::setw(8)<<n; return s.str(); }
int main(int argc, char** argv) {
 try {
  if(argc!=3)throw std::runtime_error("usage: export_eot_characters game_data inventory.json");
  json out={{"packages",json::array()}};
  std::vector<fs::path> paths;
  for(auto& e:fs::directory_iterator(argv[1]))if(e.path().extension()==".pkz")paths.push_back(e.path());
  std::sort(paths.begin(),paths.end());
  for(auto& path:paths) {
   json p={{"package",path.filename().string()},{"resources",json::array()},{"errors",json::array()}};
   try {
    PKPackage pkg; pkg.ReadFromFile(path.string());
    for(const auto& root:pkg.rootChunks)root.ForEachDescendant([&](const CMChunk& c){
     if(c.GetMaskedID()!=GenSub_Resource)return;
     const auto* hc=c.FindChild(GenSub_ResourceHeader);if(!hc)return;
     CMChunkResourceHeader h(*hc);
     if(h.GetResourceType()!=kCMResourceType_Hierarchy && h.GetResourceType()!=kCMResourceType_HAnim && h.GetResourceType()!=kCMResourceType_Geometry)return;
     json r={{"name",h.GetName()},{"crc",hex(h.GetCRC())},{"type",h.GetRawResourceType()},{"offset",c.offset}};
     try {
      if(h.GetResourceType()==kCMResourceType_Hierarchy){auto sk=RZHierarchy::Load(c,false);r["bones"]=sk.bones.size();}
      if(h.GetResourceType()==kCMResourceType_HAnim){auto a=RZHAnim::Load(pkg,c,RZHAnim::LoadMode::Metadata);r["rig_crc"]=hex(a.info.hierarchyCRC);r["tracks"]=a.tracks.size();r["duration"]=a.info.duration;r["interval"]=a.info.interval;r["flags"]=a.info.flags;r["morphs"]=a.info.morphCount;}
     }catch(const std::exception& ex){r["error"]=ex.what();}
     p["resources"].push_back(r);
    });
   }catch(const std::exception& ex){p["errors"].push_back(ex.what());}
   std::cout<<path.filename().string()<<" "<<p["resources"].size()<<std::endl;
   out["packages"].push_back(p);
  }
  std::ofstream(argv[2])<<out.dump(2);
 }catch(const std::exception& ex){std::cerr<<ex.what()<<std::endl;return 1;}
}
