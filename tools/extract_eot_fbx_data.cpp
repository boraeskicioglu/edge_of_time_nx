#include "eot_gltf_export.h"
#include <nlohmann/json.hpp>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <set>
using json=nlohmann::json; namespace fs=std::filesystem;
std::string Hex(uint32_t n){std::ostringstream s;s<<std::hex<<std::setfill('0')<<std::setw(8)<<n;return s.str();}
std::string Safe(std::string s){for(char& c:s)if(!std::isalnum(static_cast<unsigned char>(c))&&c!='-'&&c!='_')c='_';return s;}
void WriteJson(fs::path p,const json& j){std::ofstream f(p);f<<j.dump(2);if(!f)throw std::runtime_error("write failed: "+p.string());}
json Transform(const CMTransforms& t){return {{"t",t.translation},{"q",t.rotation},{"s",t.scale}};}
json RigJson(const RZHierarchy& rig){json bones=json::array();for(const auto& b:rig.bones)bones.push_back({{"name",b.name},{"crc",Hex(b.crc)},{"parent",b.parent},{"bind",Transform(b.bind)}});return {{"name",rig.name},{"crc",Hex(rig.crc)},{"bones",bones}};}
template<class F>void Resources(const PKPackage& pkg,F f){for(const auto& root:pkg.rootChunks)root.ForEachDescendant([&](const CMChunk& c){if(c.GetMaskedID()==GenSub_Resource)if(auto* h=c.FindChild(GenSub_ResourceHeader))f(c,CMChunkResourceHeader(*h));});}
void AttachCutsceneKeys(PKPackage& pkg){
 std::map<uint32_t,std::vector<CMChunk>> buffers;
 Resources(pkg,[&](const CMChunk& c,const CMChunkResourceHeader& h){
  if(h.GetResourceType()!=kCMResourceType_CutScene)return;
  auto* actors=c.FindDescendantIf([](const CMChunk& n){return n.GetMaskedID()==CutScene_Data;});
  const auto* post=pkg.FindRootAtOffset(h.GetDataOffset());
  if(!actors||!post||actors->data.size()%24)return;
  std::vector<uint32_t> anims;for(size_t at=4;at<actors->data.size();at+=24){size_t off=at;anims.push_back(actors->Read<uint32_t>(off));}
  if(anims.empty())return;
  size_t index=0;
  for(const auto& block:post->children)if(block.GetMaskedID()==HAnim_Resource){
   if(block.version!=3||block.data.size()<16)throw std::runtime_error("unsupported cutscene animation buffer");
   auto key=CMChunk::Leaf(HAnim_Resource,5,block.data);
   buffers[anims[index%anims.size()]].push_back(std::move(key));++index;
  }
  if(index%anims.size())throw std::runtime_error("cutscene actor buffer count mismatch");
 });
 std::vector<std::pair<uint64_t,uint32_t>> pending;
 Resources(pkg,[&](const CMChunk&,const CMChunkResourceHeader& h){if(h.GetResourceType()==kCMResourceType_HAnim&&buffers.count(h.GetCRC()))pending.emplace_back(h.GetDataOffset(),h.GetCRC());});
 for(auto [offset,crc]:pending){auto* post=pkg.FindRootAtOffset(offset);if(!post||post->FindChild(HAnim_Resource))continue;for(auto& b:buffers[crc])post->AddChild(std::move(b));}
}
void RawChunk(std::ofstream& f,const CMChunk& c){std::ostringstream s(std::ios::binary);c.Write(s,false);auto bytes=s.str();f.write(bytes.data(),bytes.size());}
int main(int argc,char** argv){try{
 if(argc!=3)throw std::runtime_error("usage: extract_eot_fbx_data game_data output");
 const fs::path data=argv[1],out=argv[2];fs::create_directories(out/"clips");fs::create_directories(out/"raw");
 PKPackage base;base.ReadFromFile((data/"BaseGameplay.pkz").string());
 RZHierarchy rig;Resources(base,[&](const CMChunk& c,const CMChunkResourceHeader& h){if(h.GetResourceType()==kCMResourceType_Hierarchy&&h.GetCRC()==0x2d225a8f)rig=RZHierarchy::Load(c,false);});
 if(rig.bones.size()!=102)throw std::runtime_error("expected shared 102-bone hero rig");
 WriteJson(out/"rig.json",RigJson(rig));
 json manifest={{"rig",RigJson(rig)},{"models",json::array()},{"clips",json::array()},{"duplicates",json::array()},{"errors",json::array()},{"packages",json::array()}};
 Resources(base,[&](const CMChunk&,const CMChunkResourceHeader& h){
  if(h.GetResourceType()!=kCMResourceType_Geometry||(h.GetName()!="SpiderManAmazing[Hi]"&&h.GetName()!="SpiderMan2099[Hi]"))return;
  auto geom=RZGeometry::Load(base,h);auto skin=RZGeometrySkin::Load(base,h,geom);skin.Validate(rig);
  std::string character=h.GetName()=="SpiderMan2099[Hi]"?"SpiderMan2099":"SpiderMan";
  ExportGeometryGlb((out/(character+".glb")).string(),geom,{},&rig,&skin);
  json mats=json::array();for(const auto& m:geom.materials){json sam=json::array();for(const auto& s:m.samplers)sam.push_back({{"crc",Hex(s.crc)},{"path",s.sourcePath}});mats.push_back({{"name",m.name},{"diffuse_crc",Hex(m.textureCRC)},{"samplers",sam}});}
  size_t vertices=0,triangles=0;for(auto& m:geom.meshes){vertices+=m.VertexCount();triangles+=m.TriangleCount();}
  manifest["models"].push_back({{"character",character},{"name",h.GetName()},{"crc",Hex(h.GetCRC())},{"vertices",vertices},{"triangles",triangles},{"meshes",geom.meshes.size()},{"materials",mats}});
 });
 if(manifest["models"].size()!=2)throw std::runtime_error("two hero models not found");
 // Texture locations for material CRC resolution, without touching game files.
 for(auto pack:{"BaseGameplay.pkz","BaseHero.pkz","BaseAmazing.pkz","Base2099.pkz"}){
  PKPackage p;p.ReadFromFile((data/pack).string());Resources(p,[&](const CMChunk&,const CMChunkResourceHeader& h){if(h.GetResourceType()==kCMResourceType_Texture)manifest["textures"].push_back({{"package",pack},{"name",h.GetName()},{"crc",Hex(h.GetCRC())}});});
 }
 std::vector<fs::path> paths;for(auto& e:fs::directory_iterator(data))if(e.path().extension()==".pkz")paths.push_back(e.path());std::sort(paths.begin(),paths.end());
 std::set<std::string> seen;
 for(auto& path:paths){
  PKPackage pkg;pkg.ReadFromFile(path.string());AttachCutsceneKeys(pkg);size_t count=0;
  Resources(pkg,[&](const CMChunk& c,const CMChunkResourceHeader& h){
   if(h.GetResourceType()!=kCMResourceType_HAnim)return;
   auto meta=RZHAnim::Load(pkg,c,RZHAnim::LoadMode::Metadata);
   auto name=h.GetName();std::string lower=name;std::transform(lower.begin(),lower.end(),lower.begin(),[](unsigned char c){return std::tolower(c);});
   if(meta.info.hierarchyCRC!=0x2d225a8f&&meta.info.hierarchyCRC!=0x6e503644&&meta.info.hierarchyCRC!=0x17ce8e22&&lower.find("spiderman")==std::string::npos)return;
   auto key=Hex(h.GetCRC())+"_"+Hex(h.GetPostLoadDataCRC());
   if(!seen.insert(key).second){manifest["duplicates"].push_back({{"key",key},{"package",path.filename().string()},{"name",name}});return;}
   json entry={{"key",key},{"crc",Hex(h.GetCRC())},{"name",name},{"package",path.filename().string()},{"rig_crc",Hex(meta.info.hierarchyCRC)},{"flags",meta.info.flags},{"morphs",meta.info.morphCount},{"duration",meta.info.duration},{"interval",meta.info.interval},{"additive",meta.IsAdditive()}};
   try{
    const auto* post=pkg.FindRootAtOffset(h.GetDataOffset());if(!post)throw std::runtime_error("missing post-load");
    std::ofstream raw(out/"raw"/(key+".pak"),std::ios::binary);RawChunk(raw,c);RawChunk(raw,*post);
    auto clip=RZHAnim::Load(pkg,c);auto mapping=clip.Map(rig);
    if(mapping.empty()||!std::all_of(mapping.begin(),mapping.end(),[](int i){return i>=0;}))throw std::runtime_error("clip requires a different skeleton (retained raw)");
    RZHierarchy samplingRig=rig;
    if(clip.IsAdditive()){for(auto& b:samplingRig.bones)b.bind=CMTransforms{};clip.info.flags&=~1u;}
    const float hz=1.f/clip.info.interval;
    const uint32_t frames=std::max(2,int(std::ceil(clip.info.duration*hz))+1),bones=rig.bones.size();
    std::string category=meta.IsAdditive()?"Additive_Deltas":(path.filename()=="Base2099.pkz"?"SpiderMan2099":path.filename()=="BaseAmazing.pkz"?"SpiderMan":"Shared");
    if(!meta.IsAdditive()&&path.filename()!="BaseHero.pkz"&&path.filename()!="BaseGameplay.pkz"&&path.filename()!="Base2099.pkz"&&path.filename()!="BaseAmazing.pkz"){
      if(lower.find("spiderman2099")!=std::string::npos||meta.info.hierarchyCRC==0x17ce8e22)category="SpiderMan2099";
      else if(lower.find("spidermanamazing")!=std::string::npos||meta.info.hierarchyCRC==0x6e503644)category="SpiderMan";
    }
    auto shortname=name.substr(0,name.find('#'));auto filename=Safe(shortname)+"__"+key;
    std::ofstream f(out/"clips"/(filename+".bin"),std::ios::binary);
    f.write("EOTA0001",8);f.write(reinterpret_cast<const char*>(&frames),4);f.write(reinterpret_cast<const char*>(&bones),4);
    for(uint32_t frame=0;frame<frames;++frame){float time=std::min(clip.info.duration,float(frame)/hz);f.write(reinterpret_cast<char*>(&time),4);auto pose=clip.Sample(samplingRig,time);for(auto& t:pose){f.write(reinterpret_cast<char*>(t.translation.data()),12);f.write(reinterpret_cast<char*>(t.rotation.data()),16);f.write(reinterpret_cast<char*>(t.scale.data()),12);}}
    if(!f)throw std::runtime_error("animation write failed");
    entry["file"]=filename+".bin";entry["category"]=category;entry["frames"]=frames;entry["sample_hz"]=hz;entry["tracks"]=mapping;entry["status"]="decoded_skeletal";
    count++;
   }catch(const std::exception& ex){entry["status"]="raw_only";entry["error"]=ex.what();manifest["errors"].push_back(entry);}
   manifest["clips"].push_back(entry);
  });
  manifest["packages"].push_back(path.filename().string());std::cout<<path.filename().string()<<" clips="<<count<<" total="<<manifest["clips"].size()<<std::endl;
  WriteJson(out/"manifest.json",manifest);
 }
 WriteJson(out/"manifest.json",manifest);std::cout<<"FINISHED "<<manifest["clips"].size()<<" clips, "<<manifest["errors"].size()<<" errors"<<std::endl;
}catch(const std::exception& ex){std::cerr<<ex.what()<<std::endl;return 1;}}
