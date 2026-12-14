// SPDX-License-Identifier: GPL-3.0-or-later
#include <cstdint>
#include <shared_mutex>
#include <unordered_map>
#include <vector>
#include <memory>
#include <iostream>
#include "postprocess_specialization.h"
using u32=std::uint32_t;using u64=std::uint64_t;
struct ShaderCacheEntry{u32 specConstantsMask;};struct VertexInput{};struct InputLayout{u64 key=99;u32 streamMask=1;};
struct PipelineState{u64 vsHash=0,psHash=0,layoutKey=0;u32 spec=0;bool velocity=false;void* vs=nullptr;void* ps=nullptr;InputLayout* layout=nullptr;};
struct PsoRecord{PipelineState state;u32 declCount=1;std::uint8_t declRaw[16]{};std::uint16_t templateIndex=0;};
struct VideoState{bool ready=true,device=true;};struct Cache{std::shared_mutex mutex;std::unordered_map<u64,int> map;};static Cache c;
Cache& cache(){return c;}static u64 HashPipelineState(const PipelineState& s){return s.spec;}
static ShaderCacheEntry none{7},selected{263};static const ShaderCacheEntry* FindShaderCacheEntry(u64 hash){return hash==1?&none:(hash==2 || hash==eot::nx::kPostprocessShader)?&selected:nullptr;}
enum class PsoBuildResult{Skipped,Existing,Built,Failed};enum class PsoSource{LocalCsv};enum class VsVariant{Velocity,Trimmed};
static bool motion=false,ubo=true,valid_shader=true,valid_layout=true,post_enabled=false;static u32 compiled_spec=0,shader_spec_vs=0,shader_spec_ps=0;
namespace Settings{bool MotionVectors(){return motion;}}
namespace eot::nx{constexpr u32 kShaderUniformSpec=256;bool ShaderUniformEnabled(){return ubo;}bool PostprocessSpecializationEnabled(){return post_enabled;}}
static VsVariant VsVariantFor(const ShaderCacheEntry*,const ShaderCacheEntry*,bool,bool velocity){return velocity?VsVariant::Velocity:VsVariant::Trimmed;}
static void* GetHostShaderByHash(VideoState&,u64,u32 spec,bool pixel,bool,VsVariant){(pixel?shader_spec_ps:shader_spec_vs)=spec;return valid_shader?reinterpret_cast<void*>(1):nullptr;}
static void VertexInputsFromEntry(const ShaderCacheEntry&,std::vector<VertexInput>&){}
static InputLayout* GetInputLayoutFromRaw(u64,const std::vector<VertexInput>&,const std::uint8_t*,u32){static InputLayout l;return valid_layout?&l:nullptr;}
static void CanonicalizePipelineState(PipelineState& st,u32 mask,u32){st.spec&=mask;}
static bool GetOrCreatePipeline(VideoState&,const PipelineState& st,bool worker,PsoSource,std::uint16_t){if(!worker)std::exit(3);compiled_spec=st.spec;return true;}
#include "actual-precompile.inc"
#define EOT_ERROR(...) ((void)0)
struct FailureEntry{void* pipeline;PsoSource source;unsigned templateIndex;bool used;};
struct FailureCache{unsigned failures=0;std::unordered_map<u64,FailureEntry> map;};static FailureCache failure_cache;
static void* TestFailedPrecompile(bool worker){auto& c=failure_cache;const bool pso=false;const u64 key=55;using Entry=FailureEntry;const auto source=PsoSource::LocalCsv;unsigned template_index=0;
#include "actual-failed-precompile.inc"
return reinterpret_cast<void*>(1);}
static unsigned count=0;static void check(bool ok){++count;if(!ok){std::cerr<<"FAIL "<<count<<'\n';std::exit(2);}}
int main(){
 VideoState s;PsoRecord r;
 for(u64 vs:{1,2})for(u64 ps:{0,1,2})for(u32 spec:{0u,7u,256u,263u,0xffffffffu})for(bool on:{false,true}){
  r.state.vsHash=vs;r.state.psHash=ps;r.state.spec=spec;ubo=on;
  const u32 expected=((spec&~256u)|((on&&(vs==2||ps==2))?256u:0u))&((vs==2||ps==2)?263u:7u);
  check(BuildPipelineFromRecord(s,r,PsoSource::LocalCsv)==PsoBuildResult::Built);check(compiled_spec==expected);
  check((shader_spec_vs&256u)==((on&&(vs==2||ps==2))?256u:0u));if(ps)check(shader_spec_ps==shader_spec_vs);
 }
 // Execute the actual prewarm consumer with every encoded effect word. The
 // disabled profile must strip its extra key bits; UBO selection stays independent.
 for(u32 word=0;word<=eot::nx::kPostprocessFlags;++word)for(bool post:{false,true})for(bool on:{false,true}){
  r.state.vsHash=1;r.state.psHash=eot::nx::kPostprocessShader;
  r.state.spec=eot::nx::PostprocessSpec(r.state.psHash,word,true)|256u|2u;
  post_enabled=post;ubo=on;
  check(BuildPipelineFromRecord(s,r,PsoSource::LocalCsv)==PsoBuildResult::Built);
  check(compiled_spec==(eot::nx::PostprocessSpec(r.state.psHash,word,post)|(on?256u:0u)|2u));
 }
 post_enabled=false;
 r.state.vsHash=99;check(BuildPipelineFromRecord(s,r,PsoSource::LocalCsv)==PsoBuildResult::Skipped);
 r.state.vsHash=1;r.declCount=0;check(BuildPipelineFromRecord(s,r,PsoSource::LocalCsv)==PsoBuildResult::Skipped);r.declCount=33;check(BuildPipelineFromRecord(s,r,PsoSource::LocalCsv)==PsoBuildResult::Skipped);r.declCount=1;
 valid_shader=false;check(BuildPipelineFromRecord(s,r,PsoSource::LocalCsv)==PsoBuildResult::Skipped);valid_shader=true;valid_layout=false;check(BuildPipelineFromRecord(s,r,PsoSource::LocalCsv)==PsoBuildResult::Skipped);valid_layout=true;
 r.state.velocity=true;check(BuildPipelineFromRecord(s,r,PsoSource::LocalCsv)==PsoBuildResult::Skipped);motion=true;check(BuildPipelineFromRecord(s,r,PsoSource::LocalCsv)==PsoBuildResult::Built);
 s.ready=false;check(BuildPipelineFromRecord(s,r,PsoSource::LocalCsv)==PsoBuildResult::Skipped);
 for(bool worker:{false,true})for(bool existing:{false,true}){
  failure_cache.map.clear();failure_cache.failures=0;
  if(existing)failure_cache.map.emplace(55,FailureEntry{reinterpret_cast<void*>(7),PsoSource::LocalCsv,9,true});
  check(TestFailedPrecompile(worker)==nullptr);check(failure_cache.failures==1);
  check(failure_cache.map.size()==(existing||!worker?1:0));
 }
 std::cout<<"PASS: "<<count<<" actual precompile UBO specialization/validation cases\n";
}
