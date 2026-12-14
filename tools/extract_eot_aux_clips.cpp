#define main EotExtractMain
#include "extract_eot_fbx_data.cpp"
#undef main
int main(){try{
 const fs::path data="assets/game_root/Data",out="out/character-export/decoded/extras";fs::create_directories(out);
 json report=json::array();
 for(auto [pack,crc]:std::vector<std::pair<std::string,uint32_t>>{{"03A_SMA_005_Office_T.pkz",0xc1670096},{"05B_SM99_PortalRoom_PiP.pkz",0x2e7ba6ac}}){
  PKPackage pkg;pkg.ReadFromFile((data/pack).string());AttachCutsceneKeys(pkg);
  Resources(pkg,[&](const CMChunk& c,const CMChunkResourceHeader& h){if(h.GetResourceType()!=kCMResourceType_HAnim||h.GetCRC()!=crc)return;
   auto clip=RZHAnim::Load(pkg,c);RZHierarchy rig;
   Resources(pkg,[&](const CMChunk& sc,const CMChunkResourceHeader& sh){if(sh.GetResourceType()==kCMResourceType_Hierarchy&&sh.GetCRC()==clip.info.hierarchyCRC)rig=RZHierarchy::Load(sc,false);});
   if(rig.bones.empty()){PKPackage common;common.ReadFromFile((data/"Main.pkz").string());Resources(common,[&](const CMChunk& sc,const CMChunkResourceHeader& sh){if(sh.GetResourceType()==kCMResourceType_Hierarchy&&sh.GetCRC()==clip.info.hierarchyCRC)rig=RZHierarchy::Load(sc,false);});}
   if(rig.bones.empty())throw std::runtime_error("extra rig missing");
   auto map=clip.Map(rig);if(!std::all_of(map.begin(),map.end(),[](int n){return n>=0;}))throw std::runtime_error("extra bone mismatch");
   RZGeometry g;g.name="Placeholder_Remove";RZGeometry::Mesh m;m.positions={0,0,0,.01f,0,0,0,.01f,0};m.indices={0,1,2};g.meshes.push_back(m);
   const std::string file=crc==0xc1670096?"SpiderMan_Mask_Conversation":"Cutscene_Camera_SpiderMan_Dies";
   ExportGeometryGlb((out/(file+".glb")).string(),g,{},&rig,nullptr,&clip,1.f/clip.info.interval);
   report.push_back({{"file",file},{"source",pack},{"name",clip.name},{"bones",rig.bones.size()},{"duration",clip.info.duration}});
  });
 }
 WriteJson(out/"manifest.json",report);std::cout<<report.dump(2)<<std::endl;
}catch(const std::exception& ex){std::cerr<<ex.what()<<std::endl;return 1;}}
