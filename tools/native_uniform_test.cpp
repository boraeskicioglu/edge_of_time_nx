// Execute the actual descriptor binder against recording Vulkan entry points.
#include <vulkan/vulkan.h>
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <map>
#include <memory>
#include <set>
#include <vector>
using u32=std::uint32_t;using u64=std::uint64_t;using u8=std::uint8_t;
#include "shader_uniforms.h"
#define REXCVAR_GET(x) true
#define EOT_ERROR(...) (++errors)
#define EOT_INFO(...) ((void)0)
static unsigned errors=0,binds=0,writes=0,resets=0,poolsCreated=0,poolsDestroyed=0,layoutsDestroyed=0;
static bool poolFail=false,setFail=false,pipelineFail=false;
static std::uintptr_t nextId=1000;
template<class T>T handle(std::uintptr_t n){return reinterpret_cast<T>(n);}
static std::map<VkDescriptorSet,VkDescriptorPool> owners;
static std::map<VkDescriptorSet,std::array<VkDescriptorBufferInfo,3>> descriptors;
static std::vector<std::array<std::uint32_t,3>> boundOffsets;
extern "C" {
VKAPI_ATTR VkResult VKAPI_CALL vkCreateDescriptorSetLayout(VkDevice,const VkDescriptorSetLayoutCreateInfo* p,const VkAllocationCallbacks*,VkDescriptorSetLayout* out){
 assert(p->bindingCount==3);
 for(unsigned i=0;i<3;++i)assert(p->pBindings[i].binding==i&&p->pBindings[i].descriptorType==VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC&&p->pBindings[i].stageFlags==(i==0?VK_SHADER_STAGE_VERTEX_BIT:i==1?VK_SHADER_STAGE_FRAGMENT_BIT:VK_SHADER_STAGE_VERTEX_BIT|VK_SHADER_STAGE_FRAGMENT_BIT));
 *out=handle<VkDescriptorSetLayout>(++nextId);return VK_SUCCESS;
}
VKAPI_ATTR VkResult VKAPI_CALL vkCreatePipelineLayout(VkDevice,const VkPipelineLayoutCreateInfo* p,const VkAllocationCallbacks*,VkPipelineLayout* out){
 assert(p->setLayoutCount==6&&p->pushConstantRangeCount==1);
 assert(p->pPushConstantRanges[0].size==88);
 for(unsigned i=0;i<5;++i)assert(p->pSetLayouts[i]==handle<VkDescriptorSetLayout>(i+10));
 if(pipelineFail)return VK_ERROR_OUT_OF_HOST_MEMORY;
 *out=handle<VkPipelineLayout>(++nextId);return VK_SUCCESS;
}
VKAPI_ATTR void VKAPI_CALL vkDestroyPipelineLayout(VkDevice,VkPipelineLayout,const VkAllocationCallbacks*){}
VKAPI_ATTR void VKAPI_CALL vkDestroyDescriptorSetLayout(VkDevice,VkDescriptorSetLayout,const VkAllocationCallbacks*){++layoutsDestroyed;}
VKAPI_ATTR VkResult VKAPI_CALL vkCreateDescriptorPool(VkDevice,const VkDescriptorPoolCreateInfo* p,const VkAllocationCallbacks*,VkDescriptorPool* out){
 assert(p->maxSets==256&&p->poolSizeCount==1&&p->pPoolSizes[0].descriptorCount==768);
 if(poolFail)return VK_ERROR_OUT_OF_HOST_MEMORY;
 *out=handle<VkDescriptorPool>(++nextId);++poolsCreated;return VK_SUCCESS;
}
VKAPI_ATTR VkResult VKAPI_CALL vkAllocateDescriptorSets(VkDevice,const VkDescriptorSetAllocateInfo* p,VkDescriptorSet* out){
 assert(p->descriptorSetCount==1);
 if(setFail)return VK_ERROR_OUT_OF_POOL_MEMORY;
 *out=handle<VkDescriptorSet>(++nextId);owners[*out]=p->descriptorPool;return VK_SUCCESS;
}
VKAPI_ATTR void VKAPI_CALL vkUpdateDescriptorSets(VkDevice,uint32_t n,const VkWriteDescriptorSet* w,uint32_t,const VkCopyDescriptorSet*){
 assert(n==3&&w[0].dstSet==w[1].dstSet&&w[0].dstSet==w[2].dstSet&&!descriptors.contains(w[0].dstSet));
 std::array<VkDescriptorBufferInfo,3> infos;
 for(unsigned i=0;i<3;++i){assert(w[i].dstBinding==i&&w[i].descriptorCount==1&&w[i].pBufferInfo->offset==0);infos[i]=*w[i].pBufferInfo;}
 assert(infos[0].range==4096&&infos[1].range==3584&&infos[2].range==944);descriptors[w[0].dstSet]=infos;++writes;
}
VKAPI_ATTR void VKAPI_CALL vkCmdBindDescriptorSets(VkCommandBuffer,VkPipelineBindPoint b,VkPipelineLayout,uint32_t first,uint32_t count,const VkDescriptorSet* s,uint32_t n,const uint32_t* offsets){
 assert(b==VK_PIPELINE_BIND_POINT_GRAPHICS&&first==5&&count==1&&n==3&&descriptors.contains(*s));
 assert(offsets[0]%256==0&&offsets[1]%256==0&&offsets[2]%256==0);boundOffsets.push_back({offsets[0],offsets[1],offsets[2]});++binds;
}
VKAPI_ATTR VkResult VKAPI_CALL vkResetDescriptorPool(VkDevice,VkDescriptorPool p,VkDescriptorPoolResetFlags){
 ++resets;for(auto it=owners.begin();it!=owners.end();){if(it->second==p){descriptors.erase(it->first);it=owners.erase(it);}else ++it;}return VK_SUCCESS;
}
VKAPI_ATTR void VKAPI_CALL vkDestroyDescriptorPool(VkDevice,VkDescriptorPool p,const VkAllocationCallbacks*){++poolsDestroyed;vkResetDescriptorPool({},p,0);}
}
namespace plume {
namespace RenderBufferFlag {constexpr unsigned CONSTANT=1;}
struct RenderBuffer{virtual ~RenderBuffer()=default;};
struct VulkanBuffer:RenderBuffer{VkBuffer vk{};struct Desc{u64 size=1<<20;unsigned flags=1;}desc;};
struct RenderDevice{virtual ~RenderDevice()=default;};
struct VulkanDevice:RenderDevice{VkDevice vk=handle<VkDevice>(1);VkPhysicalDeviceProperties physicalDeviceProperties{};};
struct VulkanDescriptorSetLayout{VkDescriptorSetLayout vk{};};
struct RenderPipelineLayout{virtual ~RenderPipelineLayout()=default;};
struct VulkanPipelineLayout:RenderPipelineLayout{VkPipelineLayout vk=handle<VkPipelineLayout>(2);std::vector<VkPushConstantRange>pushConstantRanges{{VK_SHADER_STAGE_VERTEX_BIT|VK_SHADER_STAGE_FRAGMENT_BIT,0,88}};std::vector<VulkanDescriptorSetLayout*>descriptorSetLayouts;};
struct RenderCommandList{virtual ~RenderCommandList()=default;};
struct VulkanCommandList:RenderCommandList{VkCommandBuffer vk=handle<VkCommandBuffer>(3);};
}
namespace eot::gpu {
constexpr unsigned kNumFrames=2;
struct SharedConstants{char bytes[944];};
struct UploadAlloc{plume::RenderBuffer*buffer=nullptr;u64 offset=0;u8*cpu=nullptr;u64 size=0,gpuVa=0;};
struct VideoState{std::unique_ptr<plume::RenderDevice>device;std::unique_ptr<plume::RenderPipelineLayout>pipeline_layout;plume::RenderCommandList*command_list;unsigned slot=0;unsigned recording_slot()const{return slot;}};
}
#include "actual-uniforms.inc"
int main(){
 using namespace eot::nx;using namespace eot::gpu;unsigned cases=0;
 VideoState s;s.device=std::make_unique<plume::VulkanDevice>();s.pipeline_layout=std::make_unique<plume::VulkanPipelineLayout>();
 plume::VulkanCommandList cmd;s.command_list=&cmd;
 auto*device=static_cast<plume::VulkanDevice*>(s.device.get());auto*layout=static_cast<plume::VulkanPipelineLayout*>(s.pipeline_layout.get());
 std::array<plume::VulkanDescriptorSetLayout,5> original;
 for(unsigned i=0;i<5;++i){original[i].vk=handle<VkDescriptorSetLayout>(i+10);layout->descriptorSetLayouts.push_back(&original[i]);}
 auto&limits=device->physicalDeviceProperties.limits;
 limits.minUniformBufferOffsetAlignment=256;limits.maxUniformBufferRange=65536;limits.maxBoundDescriptorSets=8;limits.maxDescriptorSetUniformBuffersDynamic=8;
 for(unsigned mode=0;mode<4;++mode){auto saved=limits;if(mode==0)limits.minUniformBufferOffsetAlignment=512;if(mode==1)limits.maxUniformBufferRange=1024;if(mode==2)limits.maxBoundDescriptorSets=5;if(mode==3)limits.maxDescriptorSetUniformBuffersDynamic=2;assert(!ShaderUniformInit(s));limits=saved;++cases;}
 pipelineFail=true;assert(!ShaderUniformInit(s));pipelineFail=false;assert(layout->vk==handle<VkPipelineLayout>(2));++cases;
 assert(ShaderUniformInit(s));assert(!ShaderUniformInit(s));++cases;
 plume::VulkanBuffer v,p,h;v.vk=handle<VkBuffer>(4);p.vk=handle<VkBuffer>(5);h.vk=handle<VkBuffer>(6);
 UploadAlloc vs{&v,0,nullptr,4096,0},ps{&p,256,nullptr,3584,0},sh{&h,512,nullptr,944,0};
 for(unsigned stage=0;stage<3;++stage)for(unsigned mode=0;mode<8;++mode){
  std::array<UploadAlloc,3>allocations{vs,ps,sh};auto& a=allocations[stage];
  auto& buffer=*static_cast<plume::VulkanBuffer*>(a.buffer);auto old=buffer.desc;auto vk=buffer.vk;
  if(mode==0)a.buffer=nullptr;if(mode==1)--a.size;if(mode==2)a.offset=1;if(mode==3)a.offset=1ull<<32;
  if(mode==4)buffer.desc.flags=0;if(mode==5)buffer.vk={};if(mode==6)buffer.desc.size=a.offset+a.size-1;if(mode==7)a.offset=1ull<<40;
  const auto before=writes;assert(!ShaderUniformBind(s,allocations[0],allocations[1],allocations[2]));
  assert(writes==before);buffer.desc=old;buffer.vk=vk;++cases;
 }
 poolFail=true;assert(!ShaderUniformBind(s,vs,ps,sh));poolFail=false;++cases;
 setFail=true;assert(!ShaderUniformBind(s,vs,ps,sh));setFail=false;++cases;
 assert(ShaderUniformBind(s,vs,ps,sh));auto before=binds;assert(ShaderUniformBind(s,vs,ps,sh)&&binds==before&&writes==1);++cases;
 for(unsigned i=1;i<17;++i){vs.offset=(i+3)*256;ps.offset=i*256;sh.offset=(i+2)*256;assert(ShaderUniformBind(s,vs,ps,sh));assert(writes==1);++cases;}
 ShaderUniformBeginCommandList();before=binds;assert(ShaderUniformBind(s,vs,ps,sh)&&binds==before+1&&writes==1);++cases;
 // Same allocation offsets with any one underlying chunk changed needs a fresh immutable set.
 std::array<plume::VulkanBuffer,3> replacement;
 for(unsigned stage=0;stage<3;++stage){
  replacement[stage].vk=handle<VkBuffer>(20+stage);
  std::array<UploadAlloc,3> allocations{vs,ps,sh};allocations[stage].buffer=&replacement[stage];
  const auto oldWrites=writes;assert(ShaderUniformBind(s,allocations[0],allocations[1],allocations[2]));
  assert(writes==oldWrites+1);++cases;
 }
 assert(ShaderUniformBind(s,vs,ps,sh)&&writes==4);++cases;
 s.slot=1;ShaderUniformBeginCommandList();assert(ShaderUniformBind(s,vs,ps,sh)&&writes==5);++cases;
 std::vector<plume::VulkanBuffer> unique(257);
 s.slot=0;for(unsigned i=0;i<unique.size();++i){unique[i].vk=handle<VkBuffer>(100+i);auto a=ps;a.buffer=&unique[i];assert(ShaderUniformBind(s,vs,a,sh));++cases;}
 assert(poolsCreated==3&&writes==262); // two pools in slot 0, one in slot 1
 ShaderUniformResetFrame(0);assert(resets==2&&descriptors.size()==1);++cases;
 auto oldPools=poolsCreated;assert(ShaderUniformBind(s,vs,ps,sh));assert(poolsCreated==oldPools);++cases;
 ShaderUniformShutdown();assert(poolsDestroyed==3&&descriptors.empty());ShaderUniformShutdown();++cases;
 assert(layoutsDestroyed==2);
 std::printf("PASS: %u actual UBO binder cases; immutable sets, dynamic offsets, limits, failures, slot reuse and shutdown\n",cases);
}
