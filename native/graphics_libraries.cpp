// SPDX-License-Identifier: GPL-3.0-or-later
// Four-part reuse inspired by LostOdysseyRecomp's pipeline-first-use-stalls.md.
// EOT keeps ALL existing static state and specialization constants: no EDS,
// skipped draws, asynchronous replacement, descriptor or shader ABI changes.
#include "graphics_libraries.h"
#include "core/logging.h"
#include <chrono>
#include <cstring>
#include <memory>
#include <mutex>
#include <unordered_map>
#include <vector>
namespace eot::nx {
namespace {
template<class T> void Add(std::string& key,const T& v) {
    key.append(reinterpret_cast<const char*>(&v),sizeof(v));
}
template<class T> void Values(std::string& key,const T* p,unsigned n) {
    Add(key,n); for(unsigned i=0;i<n;++i) Add(key,p[i]);
}
template<class... T> void Fields(std::string& key,const T&... v){(Add(key,v),...);}
// Serialize fields, never padding bytes or transient caller-side pointers.
void State(std::string& k,const VkPipelineVertexInputStateCreateInfo& v){Fields(k,v.flags,v.vertexBindingDescriptionCount,v.vertexAttributeDescriptionCount);}
void State(std::string& k,const VkPipelineInputAssemblyStateCreateInfo& v){Fields(k,v.flags,v.topology,v.primitiveRestartEnable);}
void State(std::string& k,const VkPipelineViewportStateCreateInfo& v){Fields(k,v.flags,v.viewportCount,v.scissorCount);}
void State(std::string& k,const VkPipelineRasterizationStateCreateInfo& v){
    Fields(k,v.flags,v.depthClampEnable,v.rasterizerDiscardEnable,v.polygonMode,v.cullMode,v.frontFace,
        v.depthBiasEnable,v.depthBiasConstantFactor,v.depthBiasClamp,v.depthBiasSlopeFactor,v.lineWidth);
}
void State(std::string& k,const VkPipelineMultisampleStateCreateInfo& v){
    Fields(k,v.flags,v.rasterizationSamples,v.sampleShadingEnable,v.minSampleShading,v.alphaToCoverageEnable,v.alphaToOneEnable);
}
void Stencil(std::string& k,const VkStencilOpState& v){Fields(k,v.failOp,v.passOp,v.depthFailOp,v.compareOp,v.compareMask,v.writeMask,v.reference);}
void State(std::string& k,const VkPipelineDepthStencilStateCreateInfo& v){
    Fields(k,v.flags,v.depthTestEnable,v.depthWriteEnable,v.depthCompareOp,v.depthBoundsTestEnable,
        v.stencilTestEnable,v.minDepthBounds,v.maxDepthBounds);Stencil(k,v.front);Stencil(k,v.back);
}
void State(std::string& k,const VkPipelineColorBlendStateCreateInfo& v){
    Fields(k,v.flags,v.logicOpEnable,v.logicOp,v.attachmentCount);for(float f:v.blendConstants)Add(k,f);
}
bool Dynamic(const VkGraphicsPipelineCreateInfo& i,VkDynamicState state) {
    if(i.pDynamicState) for(unsigned n=0;n<i.pDynamicState->dynamicStateCount;++n)
        if(i.pDynamicState->pDynamicStates[n]==state)return true;
    return false;
}
bool StageKey(std::string& key,const VkPipelineShaderStageCreateInfo& s) {
    if(s.pNext || !s.pName || !s.module)return false;
    Add(key,s.flags);Add(key,s.stage);Add(key,s.module);
    const auto len=std::strlen(s.pName);Add(key,len);key.append(s.pName,len);
    const bool spec=s.pSpecializationInfo!=nullptr;Add(key,spec);
    if(spec) {
        const auto& p=*s.pSpecializationInfo;
        if(p.mapEntryCount>64 || p.dataSize>4096 || (p.mapEntryCount&&!p.pMapEntries) || (p.dataSize&&!p.pData))return false;
        Add(key,p.mapEntryCount);
        for(unsigned n=0;n<p.mapEntryCount;++n) {
            const auto& e=p.pMapEntries[n];
            if(e.offset>p.dataSize || e.size>p.dataSize-e.offset)return false;
            Add(key,e.constantID);Add(key,e.offset);Add(key,e.size);
        }
        Add(key,p.dataSize);if(p.dataSize)key.append(static_cast<const char*>(p.pData),p.dataSize);
    }
    return true;
}
struct Owner {
    bool supported=false,failed=false,gameplay=false;
    std::unordered_map<std::string,VkPipeline> parts;
    std::uint64_t hits=0,builds=0,links=0,fallbacks=0;
    double buildMs=0,linkMs=0;
};
struct Registry {std::mutex mutex;std::unordered_map<VkDevice,Owner> devices;};
Registry& Libraries(){static auto* r=new Registry;return *r;}
constexpr std::size_t kMaxLibraryParts=4096;
void Clear(Owner& o,VkDevice d) {
    // Libraries cannot be bound or submitted. Successfully linked pipelines own
    // their compiled state, and remain valid after their libraries are destroyed.
    for(const auto& p:o.parts)vkDestroyPipeline(d,p.second,nullptr);
    o.parts.clear();
}
double Ms(std::chrono::steady_clock::time_point start) {
    return std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
}
}
bool GraphicsLibraryKeys(const VkGraphicsPipelineCreateInfo& i,const VkFormat* colors,
                         unsigned count,VkFormat depth,std::array<std::string,4>& keys) {
    // Conservative eligibility: extensions, tessellation and custom locations
    // keep the original full-pipeline route. No unhandled pNext is dropped.
    if(i.pNext || i.flags || i.subpass || !i.layout || !i.renderPass ||
       i.pTessellationState || i.basePipelineHandle || i.stageCount==0 || i.stageCount>3 || !i.pStages ||
       count>8 || (count&&!colors) || !i.pVertexInputState || !i.pInputAssemblyState ||
       !i.pViewportState || !i.pRasterizationState || !i.pMultisampleState ||
       !i.pDepthStencilState || !i.pColorBlendState)return false;
    const auto& v=*i.pVertexInputState;const auto& a=*i.pInputAssemblyState;
    const auto& vp=*i.pViewportState;const auto& r=*i.pRasterizationState;
    const auto& m=*i.pMultisampleState;const auto& d=*i.pDepthStencilState;
    const auto& b=*i.pColorBlendState;
    if(v.pNext||a.pNext||vp.pNext||r.pNext||m.pNext||d.pNext||b.pNext ||
       v.vertexBindingDescriptionCount>32 || v.vertexAttributeDescriptionCount>32 ||
       (v.vertexBindingDescriptionCount&&!v.pVertexBindingDescriptions) ||
       (v.vertexAttributeDescriptionCount&&!v.pVertexAttributeDescriptions) ||
       vp.pViewports || vp.pScissors || r.rasterizerDiscardEnable ||
       b.attachmentCount!=count || (count&&!b.pAttachments) ||
       !Dynamic(i,VK_DYNAMIC_STATE_VIEWPORT) || !Dynamic(i,VK_DYNAMIC_STATE_SCISSOR))return false;
    if(i.pDynamicState && (i.pDynamicState->pNext || i.pDynamicState->flags || i.pDynamicState->dynamicStateCount>3))return false;
    if(i.pDynamicState)for(unsigned n=0;n<i.pDynamicState->dynamicStateCount;++n) {
        auto s=i.pDynamicState->pDynamicStates[n];
        if(s!=VK_DYNAMIC_STATE_VIEWPORT && s!=VK_DYNAMIC_STATE_SCISSOR && s!=VK_DYNAMIC_STATE_DEPTH_BIAS)return false;
    }
    for(unsigned n=0;n<4;++n)keys[n]=std::string(1,char('0'+n));
    State(keys[0],v);State(keys[0],a);
    // EOT uses real vertex declarations. Serialize values instead of rejecting
    // every game pipeline that has bindings (Native028's 1480 fallbacks).
    for(unsigned n=0;n<v.vertexBindingDescriptionCount;++n) {
        const auto& b=v.pVertexBindingDescriptions[n];Fields(keys[0],b.binding,b.stride,b.inputRate);
    }
    for(unsigned n=0;n<v.vertexAttributeDescriptionCount;++n) {
        const auto& a=v.pVertexAttributeDescriptions[n];Fields(keys[0],a.location,a.binding,a.format,a.offset);
    }
    // Attachment format/sample tuple is a render-pass compatibility signature
    // ONLY because the pinned Plume builder always emits the same one subpass,
    // references and attachment order for this tuple (checked by the adapter).
    for(unsigned n=1;n<4;++n) {
        Values(keys[n],colors,count);Add(keys[n],depth);Add(keys[n],m.rasterizationSamples);
        Add(keys[n],i.layout);Add(keys[n],i.subpass);
    }
    State(keys[1],vp);State(keys[1],r);
    if(i.pDynamicState)Values(keys[1],i.pDynamicState->pDynamicStates,i.pDynamicState->dynamicStateCount);
    unsigned vs=0,gs=0,ps=0;
    for(unsigned n=0;n<i.stageCount;++n) {
        const auto& s=i.pStages[n];unsigned target=0;
        if(s.stage==VK_SHADER_STAGE_VERTEX_BIT){++vs;target=1;}
        else if(s.stage==VK_SHADER_STAGE_GEOMETRY_BIT){++gs;target=1;}
        else if(s.stage==VK_SHADER_STAGE_FRAGMENT_BIT){++ps;target=2;}
        else return false;
        if(!StageKey(keys[target],s))return false;
    }
    if(vs!=1 || gs>1 || ps>1)return false;
    Add(keys[2],ps);State(keys[2],d);
    auto sample=m;sample.pSampleMask=nullptr;
    for(unsigned n=2;n<4;++n) {
        State(keys[n],sample);
        const bool mask=m.pSampleMask!=nullptr;Add(keys[n],mask);
        if(mask)Values(keys[n],m.pSampleMask,(unsigned(m.rasterizationSamples)+31)/32);
    }
    auto blend=b;blend.pAttachments=nullptr;State(keys[3],blend);
    Values(keys[3],b.pAttachments,count);
    return true;
}
void ConfigureGraphicsLibraries(VkDevice device,bool supported) {
    auto& reg=Libraries();std::lock_guard lock(reg.mutex);
    auto& o=reg.devices[device];o.supported=supported&&GraphicsLibrariesEnabled();
    EOT_INFO("[nx_gpl] supported={} enabled={} max_parts={}; static state and specialization preserved",
             supported,o.supported,kMaxLibraryParts);
}
void GraphicsLibrariesBeginGameplay() {
    auto& reg=Libraries();std::lock_guard lock(reg.mutex);
    for(auto& [device,o]:reg.devices)o.gameplay=true;
}
void ResetGraphicsLibraries(VkDevice device) {
    auto& reg=Libraries();std::lock_guard lock(reg.mutex);
    auto it=reg.devices.find(device);if(it!=reg.devices.end())Clear(it->second,device);
}
void ShutdownGraphicsLibraries(VkDevice device) {
    auto& reg=Libraries();std::lock_guard lock(reg.mutex);
    auto it=reg.devices.find(device);if(it==reg.devices.end())return;
    Clear(it->second,device);reg.devices.erase(it);
}
void ReportGraphicsLibraries() {
    auto& reg=Libraries();std::lock_guard lock(reg.mutex);
    for(const auto& [device,o]:reg.devices)
        EOT_INFO("[nx_gpl] resident={} reuse={} builds={} links={} fallback={} build_ms={:.1f} link_ms={:.1f}",
            o.parts.size(),o.hits,o.builds,o.links,o.fallbacks,o.buildMs,o.linkMs);
}
VkResult CreateGraphicsPipeline(VkDevice device,VkPipelineCache cache,const VkGraphicsPipelineCreateInfo& info,
    const VkFormat* colors,unsigned count,VkFormat depth,VkPipeline* pipeline) {
    auto full=[&]{return vkCreateGraphicsPipelines(device,cache,1,&info,nullptr,pipeline);};
    auto& reg=Libraries();std::unique_lock lock(reg.mutex);
    auto it=reg.devices.find(device);
    if(it==reg.devices.end() || !it->second.supported || it->second.failed){lock.unlock();return full();}
    auto& o=it->second;std::array<std::string,4> keys;
    if(!GraphicsLibraryKeys(info,colors,count,depth,keys)) {++o.fallbacks;lock.unlock();return full();}
    unsigned missing=0;for(const auto& k:keys)missing+=!o.parts.contains(k);
    if(o.parts.size()+missing>kMaxLibraryParts){++o.fallbacks;lock.unlock();return full();}
    VkPipeline parts[4]{};VkPipelineShaderStageCreateInfo pre[2]{},fragment{};
    unsigned preCount=0,fragmentCount=0;
    for(unsigned n=0;n<info.stageCount;++n) {
        if(info.pStages[n].stage==VK_SHADER_STAGE_FRAGMENT_BIT){fragment=info.pStages[n];++fragmentCount;}
        else pre[preCount++]=info.pStages[n];
    }
    const VkGraphicsPipelineLibraryFlagsEXT flags[4]={
        VK_GRAPHICS_PIPELINE_LIBRARY_VERTEX_INPUT_INTERFACE_BIT_EXT,
        VK_GRAPHICS_PIPELINE_LIBRARY_PRE_RASTERIZATION_SHADERS_BIT_EXT,
        VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_SHADER_BIT_EXT,
        VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_OUTPUT_INTERFACE_BIT_EXT};
    auto fail=[&](VkResult result) {
        o.failed=true;++o.fallbacks;
        EOT_WARN("[nx_gpl] library/link failed result={}; retaining full-pipeline fallback",int(result));
        lock.unlock();return full();
    };
    for(unsigned n=0;n<4;++n) {
        auto found=o.parts.find(keys[n]);
        if(found!=o.parts.end()){parts[n]=found->second;++o.hits;continue;}
        VkGraphicsPipelineLibraryCreateInfoEXT library{};
        library.sType=VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_LIBRARY_CREATE_INFO_EXT;library.flags=flags[n];
        VkGraphicsPipelineCreateInfo part{};
        part.sType=VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO;part.pNext=&library;
        part.flags=VK_PIPELINE_CREATE_LIBRARY_BIT_KHR;
        if(n==0){part.pVertexInputState=info.pVertexInputState;part.pInputAssemblyState=info.pInputAssemblyState;}
        else {
            part.layout=info.layout;part.renderPass=info.renderPass;part.subpass=info.subpass;
            if(n==1) {
                part.pStages=pre;part.stageCount=preCount;
                part.pViewportState=info.pViewportState;part.pRasterizationState=info.pRasterizationState;
                part.pDynamicState=info.pDynamicState;
            } else {
                part.pMultisampleState=info.pMultisampleState;
                if(n==2){part.pStages=fragmentCount?&fragment:nullptr;part.stageCount=fragmentCount;part.pDepthStencilState=info.pDepthStencilState;}
                else part.pColorBlendState=info.pColorBlendState;
            }
        }
        const auto start=std::chrono::steady_clock::now();
        VkResult result=vkCreateGraphicsPipelines(device,cache,1,&part,nullptr,&parts[n]);
        o.buildMs+=Ms(start);
        if(result!=VK_SUCCESS){if(parts[n])vkDestroyPipeline(device,parts[n],nullptr);return fail(result);}
        o.parts.emplace(std::move(keys[n]),parts[n]);++o.builds;
    }
    // Seed reusable parts during observed boot warmup, but keep its original
    // fully optimized complete pipelines for already known gameplay draws.
    // New combinations may fast-link after the guest starts. On the following
    // launch they too are learned, prewarmed and fully optimized.
    if(!o.gameplay){lock.unlock();return full();}
    VkPipelineLibraryCreateInfoKHR libraries{};libraries.sType=VK_STRUCTURE_TYPE_PIPELINE_LIBRARY_CREATE_INFO_KHR;
    libraries.libraryCount=4;libraries.pLibraries=parts;
    VkGraphicsPipelineCreateInfo link{};link.sType=VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO;
    link.pNext=&libraries;link.layout=info.layout;link.renderPass=info.renderPass;link.subpass=info.subpass;
    const auto start=std::chrono::steady_clock::now();
    VkResult result=vkCreateGraphicsPipelines(device,cache,1,&link,nullptr,pipeline);
    const double elapsed=Ms(start);o.linkMs+=elapsed;
    if(result!=VK_SUCCESS){if(*pipeline)vkDestroyPipeline(device,*pipeline,nullptr);*pipeline=VK_NULL_HANDLE;return fail(result);}
    ++o.links;
    if(elapsed>8.0 && o.links<=128)EOT_INFO("[nx_gpl] slow link {:.2f} ms new_parts={} resident={}",elapsed,missing,o.parts.size());
    return result;
}
}
