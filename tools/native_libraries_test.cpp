// SPDX-License-Identifier: GPL-3.0-or-later
#include "graphics_libraries.h"
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <set>
#include <vector>
static unsigned checks=0,calls=0,fullCalls=0,partCalls=0,linkCalls=0;
static unsigned failPart=0;static bool failLink=false,enabled=true;
static std::uint64_t serial=100;
static std::set<VkPipeline> live;
static const VkGraphicsPipelineCreateInfo* expectedFull=nullptr;
template<class T>T Handle(std::uint64_t n){return reinterpret_cast<T>(n);}
static void Check(bool v){++checks;if(!v){std::fprintf(stderr,"FAIL case %u\n",checks);std::abort();}}
static VKAPI_ATTR VkResult VKAPI_CALL Create(VkDevice,VkPipelineCache cache,uint32_t n,
    const VkGraphicsPipelineCreateInfo* info,const VkAllocationCallbacks* alloc,VkPipeline* output) {
    ++calls;Check(n==1 && !alloc && cache==Handle<VkPipelineCache>(9));*output=VK_NULL_HANDLE;
    if(info->flags&VK_PIPELINE_CREATE_LIBRARY_BIT_KHR) {
        ++partCalls;auto* lib=static_cast<const VkGraphicsPipelineLibraryCreateInfoEXT*>(info->pNext);
        Check(lib && lib->sType==VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_LIBRARY_CREATE_INFO_EXT && !lib->pNext);
        Check(info->flags==VK_PIPELINE_CREATE_LIBRARY_BIT_KHR);
        switch(lib->flags) {
        case VK_GRAPHICS_PIPELINE_LIBRARY_VERTEX_INPUT_INTERFACE_BIT_EXT:
            Check(info->pVertexInputState && info->pInputAssemblyState && !info->stageCount && !info->layout && !info->renderPass);break;
        case VK_GRAPHICS_PIPELINE_LIBRARY_PRE_RASTERIZATION_SHADERS_BIT_EXT:
            Check(info->stageCount && info->pRasterizationState && info->pViewportState && info->pDynamicState && !info->pColorBlendState);
            for(unsigned i=0;i<info->stageCount;++i)Check(info->pStages[i].stage!=VK_SHADER_STAGE_FRAGMENT_BIT);break;
        case VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_SHADER_BIT_EXT:
            Check(info->pDepthStencilState && info->pMultisampleState && !info->pRasterizationState && !info->pColorBlendState);
            Check(!info->stageCount || (info->stageCount==1 && info->pStages[0].stage==VK_SHADER_STAGE_FRAGMENT_BIT));break;
        case VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_OUTPUT_INTERFACE_BIT_EXT:
            Check(info->pColorBlendState && info->pMultisampleState && !info->stageCount && !info->pDepthStencilState);break;
        default:Check(false);
        }
        if(failPart && partCalls==failPart)return VK_ERROR_OUT_OF_DEVICE_MEMORY;
    } else if(info->pNext) {
        ++linkCalls;auto* lib=static_cast<const VkPipelineLibraryCreateInfoKHR*>(info->pNext);
        Check(lib->sType==VK_STRUCTURE_TYPE_PIPELINE_LIBRARY_CREATE_INFO_KHR && !lib->pNext && lib->libraryCount==4);
        Check(info->layout && info->renderPass && !info->stageCount && !info->pVertexInputState && !info->flags);
        for(unsigned i=0;i<4;++i)Check(live.contains(lib->pLibraries[i]));
        if(failLink)return VK_ERROR_UNKNOWN;
    } else {++fullCalls;Check(info==expectedFull);}
    *output=Handle<VkPipeline>(++serial);live.insert(*output);return VK_SUCCESS;
}
static VKAPI_ATTR void VKAPI_CALL Destroy(VkDevice,VkPipeline pipeline,const VkAllocationCallbacks*){Check(live.erase(pipeline)==1);}
PFN_vkCreateGraphicsPipelines vkCreateGraphicsPipelines=Create;
PFN_vkDestroyPipeline vkDestroyPipeline=Destroy;
namespace eot::nx {bool GraphicsLibrariesEnabled(){return enabled;}}
#define EOT_INFO(...)
#define EOT_WARN(...)
#include "actual-graphics-libraries.inc"
struct Fixture {
    VkVertexInputBindingDescription binding{};
    VkPipelineVertexInputStateCreateInfo vertex{VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo assembly{VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
    VkPipelineViewportStateCreateInfo viewport{VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
    VkPipelineRasterizationStateCreateInfo raster{VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
    VkPipelineMultisampleStateCreateInfo sample{VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
    VkPipelineDepthStencilStateCreateInfo depth{VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO};
    VkPipelineColorBlendStateCreateInfo blend{VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
    VkPipelineColorBlendAttachmentState attachment{};
    VkDynamicState dynamics[3]={VK_DYNAMIC_STATE_VIEWPORT,VK_DYNAMIC_STATE_SCISSOR,VK_DYNAMIC_STATE_DEPTH_BIAS};
    VkPipelineDynamicStateCreateInfo dynamic{VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO};
    VkSpecializationMapEntry maps[2]={{0,0,4},{256,4,4}};
    std::uint32_t data[2]={7,1};VkSpecializationInfo specialization{2,maps,sizeof(data),data};
    VkPipelineShaderStageCreateInfo stages[3]{};
    VkFormat color=VK_FORMAT_R16G16B16A16_SFLOAT;
    VkGraphicsPipelineCreateInfo info{};
    Fixture() {
        assembly.topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
        viewport.viewportCount=viewport.scissorCount=1;
        raster.lineWidth=1;raster.cullMode=VK_CULL_MODE_BACK_BIT;
        sample.rasterizationSamples=VK_SAMPLE_COUNT_1_BIT;
        depth.depthTestEnable=depth.depthWriteEnable=true;depth.depthCompareOp=VK_COMPARE_OP_LESS;
        attachment.colorWriteMask=15;blend.attachmentCount=1;blend.pAttachments=&attachment;
        dynamic.dynamicStateCount=3;dynamic.pDynamicStates=dynamics;
        for(unsigned i=0;i<3;++i){stages[i].sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;stages[i].module=Handle<VkShaderModule>(10+i);stages[i].pName="main";stages[i].pSpecializationInfo=&specialization;}
        stages[0].stage=VK_SHADER_STAGE_VERTEX_BIT;stages[1].stage=VK_SHADER_STAGE_FRAGMENT_BIT;stages[2].stage=VK_SHADER_STAGE_GEOMETRY_BIT;
        info.sType=VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO;info.stageCount=2;info.pStages=stages;
        info.pVertexInputState=&vertex;info.pInputAssemblyState=&assembly;info.pViewportState=&viewport;
        info.pRasterizationState=&raster;info.pMultisampleState=&sample;info.pDepthStencilState=&depth;
        info.pColorBlendState=&blend;info.pDynamicState=&dynamic;
        info.layout=Handle<VkPipelineLayout>(20);info.renderPass=Handle<VkRenderPass>(30);
    }
    std::array<std::string,4> Keys(){std::array<std::string,4> k;Check(eot::nx::GraphicsLibraryKeys(info,&color,1,VK_FORMAT_D24_UNORM_S8_UINT,k));return k;}
    VkPipeline Build(VkDevice device) {
        VkPipeline result{};expectedFull=&info;
        Check(eot::nx::CreateGraphicsPipeline(device,Handle<VkPipelineCache>(9),info,&color,1,VK_FORMAT_D24_UNORM_S8_UINT,&result)==VK_SUCCESS);
        Check(result!=VK_NULL_HANDLE);return result;
    }
};
int main() {
    using namespace eot::nx;const auto device=Handle<VkDevice>(1);
    Fixture base;const auto initial=base.Keys();
    // Semantic changes affect their actual subsets; independent shader pairs reuse.
    for(unsigned seed=1;seed<=256;++seed) {
        Fixture f;auto k=f.Keys();Check(k==initial);
        f.stages[1].module=Handle<VkShaderModule>(1000+seed);k=f.Keys();Check(k[0]==initial[0]&&k[1]==initial[1]&&k[2]!=initial[2]&&k[3]==initial[3]);
        f.stages[0].module=Handle<VkShaderModule>(2000+seed);k=f.Keys();Check(k[1]!=initial[1]&&k[0]==initial[0]&&k[3]==initial[3]);
        Fixture s;s.data[1]=seed+1;k=s.Keys();Check(k[1]!=initial[1]&&k[2]!=initial[2]&&k[0]==initial[0]&&k[3]==initial[3]);
        Fixture r;r.raster.cullMode=seed;k=r.Keys();Check(k[1]!=initial[1] || seed==VK_CULL_MODE_BACK_BIT);Check(k[2]==initial[2]&&k[3]==initial[3]);
        Fixture d;d.depth.front.reference=seed;k=d.Keys();Check(k[2]!=initial[2]&&k[1]==initial[1]&&k[3]==initial[3]);
        Fixture b;b.attachment.colorWriteMask=seed;k=b.Keys();Check(k[3]!=initial[3] || seed==15);Check(k[1]==initial[1]&&k[2]==initial[2]);
    }
    // Equivalent create infos with different stack/vector/pName/spec addresses.
    Fixture copy;char name[]="main";copy.stages[0].pName=name;Check(copy.Keys()==initial);
    copy.info.renderPass=Handle<VkRenderPass>(999);Check(copy.Keys()==initial); // compatible tuple, not handle
    Fixture geometry;geometry.info.stageCount=3;Check(geometry.Keys()[1]!=initial[1]);
    Fixture noPixel;noPixel.info.stageCount=1;Check(noPixel.Keys()[2]!=initial[2]);
    Fixture mask;VkSampleMask bits=0x7;mask.sample.pSampleMask=&bits;auto masked=mask.Keys();Check(masked[2]!=initial[2]&&masked[3]!=initial[3]);
    for(unsigned field=0;field<14;++field) {
        Fixture f;switch(field) {
        case 0:f.info.pNext=&f;break;case 1:f.sample.pNext=&f;break;case 2:f.stages[0].pNext=&f;break;
        case 3:f.info.flags=VK_PIPELINE_CREATE_DISABLE_OPTIMIZATION_BIT;break;case 4:f.vertex.vertexBindingDescriptionCount=1;f.vertex.pVertexBindingDescriptions=nullptr;break;
        case 5:f.raster.rasterizerDiscardEnable=true;break;case 6:f.dynamic.pNext=&f;break;case 7:f.dynamics[1]=VK_DYNAMIC_STATE_CULL_MODE;break;
        case 8:f.info.subpass=1;break;case 9:f.info.stageCount=0;break;case 10:f.blend.attachmentCount=2;break;
        case 11:f.maps[0].size=99;break;case 12:f.info.pTessellationState=reinterpret_cast<VkPipelineTessellationStateCreateInfo*>(&f);break;
        case 13:f.info.layout=VK_NULL_HANDLE;break;
        } std::array<std::string,4> k;Check(!GraphicsLibraryKeys(f.info,&f.color,1,VK_FORMAT_D24_UNORM_S8_UINT,k));
    }
    // Real EOT declarations, including synthetic zero-stride slots. Binding
    // arrays may move in memory; stride/format/offset changes must stay distinct.
    for(unsigned stride=0;stride<256;++stride) {
        Fixture a,b;VkVertexInputBindingDescription av{0,stride,VK_VERTEX_INPUT_RATE_VERTEX},bv=av;
        VkVertexInputAttributeDescription aa{0,0,VK_FORMAT_R32G32B32_SFLOAT,0},ba=aa;
        a.vertex.vertexBindingDescriptionCount=b.vertex.vertexBindingDescriptionCount=1;
        a.vertex.vertexAttributeDescriptionCount=b.vertex.vertexAttributeDescriptionCount=1;
        a.vertex.pVertexBindingDescriptions=&av;b.vertex.pVertexBindingDescriptions=&bv;
        a.vertex.pVertexAttributeDescriptions=&aa;b.vertex.pVertexAttributeDescriptions=&ba;
        const auto ak=a.Keys();Check(ak==b.Keys());
        bv.stride++;Check(ak[0]!=b.Keys()[0]);bv=av;
        ba.offset=4;Check(ak[0]!=b.Keys()[0]);ba=aa;
        ba.format=VK_FORMAT_R16G16B16A16_SFLOAT;Check(ak[0]!=b.Keys()[0]);
        Check(ak[1]==b.Keys()[1]&&ak[2]==b.Keys()[2]&&ak[3]==b.Keys()[3]);
    }
    ConfigureGraphicsLibraries(device,true);
    auto warm=base.Build(device);Check(partCalls==4&&linkCalls==0&&fullCalls==1);
    Destroy(device,warm,nullptr);GraphicsLibrariesBeginGameplay();
    auto first=base.Build(device);Check(partCalls==4&&linkCalls==1&&fullCalls==1);
    auto again=base.Build(device);Check(partCalls==4&&linkCalls==2);
    Fixture second;second.stages[1].module=Handle<VkShaderModule>(9999);auto other=second.Build(device);Check(partCalls==5&&linkCalls==3);
    ResetGraphicsLibraries(device);Check(live.size()==3); // linked pipelines remain alive
    for(auto p:{first,again,other})Destroy(device,p,nullptr);Check(live.empty());
    for(unsigned stage=1;stage<=4;++stage) {
        ConfigureGraphicsLibraries(device,true);failPart=partCalls+stage;
        const auto oldFull=fullCalls;auto p=base.Build(device);Check(fullCalls==oldFull+1);
        const auto oldParts=partCalls;auto q=base.Build(device);Check(partCalls==oldParts&&fullCalls==oldFull+2);
        ShutdownGraphicsLibraries(device);Destroy(device,p,nullptr);Destroy(device,q,nullptr);Check(live.empty());failPart=0;
    }
    ConfigureGraphicsLibraries(device,true);GraphicsLibrariesBeginGameplay();failLink=true;auto p=base.Build(device);Check(fullCalls>0);failLink=false;
    ShutdownGraphicsLibraries(device);Destroy(device,p,nullptr);Check(live.empty());
    ConfigureGraphicsLibraries(device,false);auto before=partCalls;p=base.Build(device);Check(partCalls==before);ShutdownGraphicsLibraries(device);Destroy(device,p,nullptr);
    enabled=false;ConfigureGraphicsLibraries(device,true);p=base.Build(device);Check(partCalls==before);ShutdownGraphicsLibraries(device);Destroy(device,p,nullptr);enabled=true;
    // Hard cap without eviction of libraries while linking. Full PSOs still draw.
    ConfigureGraphicsLibraries(device,true);GraphicsLibrariesBeginGameplay();
    for(unsigned i=0;i<2200;++i) {
        Fixture f;f.stages[0].module=Handle<VkShaderModule>(10000+i);f.stages[1].module=Handle<VkShaderModule>(20000+i);
        auto q=f.Build(device);Destroy(device,q,nullptr);
    }
    Check(Libraries().devices.at(device).parts.size()<=4096);
    Check(Libraries().devices.at(device).fallbacks>0);
    ShutdownGraphicsLibraries(device);Check(live.empty());
    std::printf("PASS: %u graphics library keys, actual Vulkan calls, reuse, fallback, cap and lifetime cases\n",checks);
}
