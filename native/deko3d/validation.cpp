// SPDX-License-Identifier: GPL-3.0-or-later
// Independent deko3d bring-up with two real EOT postprocessing shaders.
// Controlled dummy inputs: timings do not represent gameplay or a full frame.
#include <switch.h>
#ifdef EOT_VALIDATION_NVK
#include <plume_vulkan.h>
namespace plume {std::unique_ptr<RenderInterface> CreateVulkanInterface();}
#else
#include <plume_deko3d.h>
#endif
#include "validation_shaders.h"
#include "boot_progress_geometry.h"
#include "shared_abi.h"
#include <array>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <map>
#include <memory>
#include <string>
#include <vector>
#include <unistd.h>
using namespace plume;
namespace {
#ifdef EOT_VALIDATION_NVK
constexpr const char* Backend="nvk";
#else
constexpr const char* Backend="deko3d";
#endif
std::map<uint64_t,const ValidationShader*> expected;
unsigned compared=0,mismatches=0;
uint64_t Hash(const void* data,size_t size){
    uint64_t h=0xcbf29ce484222325ull;for(size_t i=0;i<size;++i){h^=static_cast<const uint8_t*>(data)[i];h*=0x100000001b3ull;}return h;
}
void Log(const char* s){std::printf("[deko3d] %s\n",s);std::fflush(stdout);}
void Clocks(){
    const Result init=clkrstInitialize();
    if(R_FAILED(init)){std::printf("[eot_dk] clocks unavailable rc=%08x\n",init);return;}
    const PcvModuleId modules[]{PcvModuleId_CpuBus,PcvModuleId_GPU,PcvModuleId_EMC};
    unsigned rates[3]{};Result status[3]{};
    for(unsigned i=0;i<3;++i){ClkrstSession session{};status[i]=clkrstOpenSession(&session,modules[i],3);
        if(R_SUCCEEDED(status[i])){status[i]=clkrstGetClockRate(&session,&rates[i]);clkrstCloseSession(&session);}}
    clkrstExit();std::printf("[eot_dk] clocks_hz cpu=%u gpu=%u mem=%u rc=%08x,%08x,%08x read_only=1\n",rates[0],rates[1],rates[2],status[0],status[1],status[2]);std::fflush(stdout);
}
bool FinishUpload(RenderBuffer* buffer,unsigned size){
#ifdef EOT_VALIDATION_NVK
    auto* b=static_cast<VulkanBuffer*>(buffer);
    // Plume's old Vulkan unmap does not flush a non-coherent VMA allocation.
    if(vmaFlushAllocation(b->device->allocator,b->allocation,0,size)!=VK_SUCCESS)return false;
#else
    (void)size;
#endif
    buffer->unmap();return true;
}
std::array<uint8_t,7> Glyph(char c){
    switch(c){case 'B':return {30,17,17,30,17,17,30};case 'C':return {14,17,16,16,16,17,14};
    case 'V':return {17,17,17,17,17,10,4};case 'X':return {17,17,10,4,10,17,17};
    case 'Q':return {14,17,17,17,21,18,13};case 'Y':return {17,17,10,4,4,4,4};
    case '+':return {0,4,4,31,4,4,0};default:return eot::nx::BootGlyph(c);}
}
void Text(RenderCommandList* cmd,const char* text,int y){
    std::vector<RenderRect> ink;
    for(int n=0;text[n]&&n<64;++n){const auto g=Glyph(text[n]);
        for(int row=0;row<7;++row)for(int col=0;col<5;++col)if(g[row]&(1<<(4-col)))
            ink.emplace_back(16+(n*6+col)*2,y+row*2,18+(n*6+col)*2,y+row*2+2);
    }
    if(!ink.empty())cmd->clearColor(0,RenderColor(1,1,1,1),ink.data(),ink.size());
}
void Hud(RenderCommandList* cmd,unsigned w,unsigned h,const eot::nx::FpsMeter& meter){
    auto hud=eot::nx::BuildFpsHud(w,h,meter.Tenths(armGetSystemTick(),1000.0/armGetSystemTickFreq()));
    auto& b=hud.background;RenderRect back(b.left,b.top,b.right,b.bottom);
    cmd->clearColor(0,RenderColor(0,0,0,1),&back,1);
    std::array<RenderRect,168> ink;
    for(unsigned i=0;i<hud.count;++i){auto&r=hud.ink[i];ink[i]=RenderRect(r.left,r.top,r.right,r.bottom);}
    if(hud.count)cmd->clearColor(0,RenderColor(1,1,1,1),ink.data(),hud.count);
}
bool Run(){
#ifdef EOT_VALIDATION_NVK
    auto api=CreateVulkanInterface();
#else
    Deko3DOptions options;options.uamFlags=1471;options.compileCore=2;options.compilePriority=0x3b;
    Deko3DSetOptions(options);SetDeko3DLogCallback(Log);
    for(auto& s:validationShaders){Deko3DShaderBlob h;std::memcpy(&h,s.blob,sizeof(h));expected.emplace(Hash(s.blob+sizeof(h),h.glslSize),&s);}
    SetDeko3DShaderCache({},[](uint64_t key,const std::vector<uint8_t>& bytes){
        const auto it=expected.find(key);if(it==expected.end()){Log("UNEXPECTED compiler source");++mismatches;return;}
        const auto&s=*it->second;const bool same=bytes.size()==s.expectedSize&&!std::memcmp(bytes.data(),s.expected,bytes.size());
        ++compared;if(!same)++mismatches;
        std::printf("[eot_dk] compiler %s host_console_identical=%d bytes=%zu\n",s.name,same,bytes.size());std::fflush(stdout);
    });
    auto api=CreateDeko3DInterface();
#endif
    auto dev=api->createDevice("");if(!dev)return false;
    Clocks();
    auto q=dev->createCommandQueue(RenderCommandListType::DIRECT);auto cmd=q->createCommandList();
    auto fence=dev->createCommandFence();auto acquired=dev->createCommandSemaphore();
#ifdef EOT_VALIDATION_NVK
    if(R_FAILED(nwindowSetDimensions(nwindowGetDefault(),1280,720)))return false;
#else
    Deko3DSetSwapChainSize(1280,720);
#endif
    auto swap=q->createSwapChain(RenderSwapChainDesc(nwindowGetDefault(),RenderFormat::B8G8R8A8_UNORM,3));
    if(!swap)return false;
    swap->setVsyncEnabled(false);
    if(!swap->resize())return false;
    std::printf("[eot_dk] requested_immediate=1 effective_vsync=%d refresh_hz=%u counter_hz=%llu fps_semantics=submitted_not_displayed\n",
        swap->isVsyncEnabled(),swap->getRefreshRate(),static_cast<unsigned long long>(armGetSystemTickFreq()));
#ifdef EOT_VALIDATION_NVK
    if(static_cast<VulkanTexture*>(swap->getTexture(0))->desc.format!=RenderFormat::B8G8R8A8_UNORM){Log("unexpected NVK swapchain format");return false;}
#endif
    std::vector<std::unique_ptr<RenderFramebuffer>> frames;
    std::vector<std::unique_ptr<RenderCommandSemaphore>> finished;
    for(unsigned i=0;i<swap->getTextureCount();++i){const auto*t=swap->getTexture(i);frames.push_back(dev->createFramebuffer(RenderFramebufferDesc(&t,1)));finished.push_back(dev->createCommandSemaphore());}
    auto draw=[&](const char* label){unsigned image=0;if(!swap->acquireTexture(acquired.get(),&image))return false;
        cmd->begin();cmd->setFramebuffer(frames[image].get());cmd->setScissors(RenderRect(0,0,1280,720));
        cmd->clearColor(0,RenderColor(.02f,.04f,.08f,1));Text(cmd.get(),"EDGE OF TIME GPU TEST",80);Text(cmd.get(),label,110);
        cmd->barriers(RenderBarrierStage::NONE,RenderTextureBarrier(swap->getTexture(image),RenderTextureLayout::PRESENT));cmd->end();
        const RenderCommandList* list=cmd.get();RenderCommandSemaphore* wait=acquired.get();RenderCommandSemaphore* signal=finished[image].get();
        q->executeCommandLists(&list,1,&wait,1,&signal,1,fence.get());q->waitForCommandFence(fence.get());return swap->present(image,&signal,1);
    };
    if(!draw("PREPARING REAL SHADERS"))return false;
    constexpr unsigned total=sizeof(validationShaders)/sizeof(validationShaders[0]);
    std::array<std::unique_ptr<RenderShader>,total> shaders;
    for(unsigned i=0;i<
#ifdef EOT_VALIDATION_NVK
        3
#else
        total
#endif
        ;++i){auto&s=validationShaders[i];
#ifdef EOT_VALIDATION_NVK
        shaders[i]=dev->createShader(s.spv,s.spvSize,i==0?"main":"shaderMain",RenderShaderFormat::SPIRV);
#else
        shaders[i]=dev->createShader(s.blob,s.size,"main",RenderShaderFormat::DEKO3D);
#endif
        if(!shaders[i])return false;}
    RenderDescriptorRange tr(RenderDescriptorRangeType::TEXTURE,0,16),sr(RenderDescriptorRangeType::SAMPLER,0,2);
    RenderDescriptorRange ur(RenderDescriptorRangeType::CONSTANT_BUFFER,0,1);
    std::array<RenderDescriptorSetDesc,8> sets{};sets[0]=RenderDescriptorSetDesc(&tr,1);sets[3]=RenderDescriptorSetDesc(&sr,1);
#ifdef EOT_VALIDATION_NVK
    sets[5]=sets[6]=sets[7]=RenderDescriptorSetDesc(&ur,1);
#endif
    RenderPipelineLayoutDesc ld;ld.descriptorSetDescs=sets.data();ld.descriptorSetDescsCount=sets.size();auto layout=dev->createPipelineLayout(ld);
    std::array<std::unique_ptr<RenderPipeline>,total-1> pipelines;
    for(unsigned i=0;i<
#ifdef EOT_VALIDATION_NVK
        2
#else
        total-1
#endif
        ;++i){RenderGraphicsPipelineDesc p;p.pipelineLayout=layout.get();p.vertexShader=shaders[0].get();p.pixelShader=shaders[i+1].get();
        p.renderTargetCount=1;p.renderTargetFormat[0]=RenderFormat::B8G8R8A8_UNORM;p.renderTargetBlend[0]=RenderBlendDesc::Copy();
        pipelines[i]=dev->createGraphicsPipeline(p);if(!pipelines[i])return false;}
    std::printf("[eot_dk] compiler compared=%u mismatches=%u\n",compared,mismatches);std::fflush(stdout);
#ifndef EOT_VALIDATION_NVK
    if(compared!=total||mismatches)return false;
#endif
    // Full-size source avoids treating a tiny texture-cache-resident source as
    // evidence about the game's real full-screen passes.
    auto td=RenderTextureDesc::Texture2D(1280,720,1,RenderFormat::R8G8B8A8_UNORM,RenderTextureFlag::RENDER_TARGET);
    auto texture=dev->createTexture(td);const RenderTexture* tex=texture.get();auto texfb=dev->createFramebuffer(RenderFramebufferDesc(&tex,1));
    cmd->begin();cmd->setFramebuffer(texfb.get());cmd->setScissors(RenderRect(0,0,1280,720));cmd->clearColor(0,RenderColor(.2f,.5f,.8f,1));
    RenderRect top(0,0,640,360),bottom(640,360,1280,720);cmd->clearColor(0,RenderColor(1,.1f,.1f,1),&top,1);cmd->clearColor(0,RenderColor(.1f,1,.1f,1),&bottom,1);
    cmd->barriers(RenderBarrierStage::GRAPHICS,RenderTextureBarrier(texture.get(),RenderTextureLayout::SHADER_READ));cmd->end();q->executeCommandLists(cmd.get(),fence.get());q->waitForCommandFence(fence.get());
    auto textures=dev->createDescriptorSet(sets[0]);for(unsigned i=0;i<16;++i)textures->setTexture(i,texture.get(),RenderTextureLayout::SHADER_READ);
    RenderSamplerDesc sd;sd.minFilter=sd.magFilter=RenderFilter::LINEAR;sd.mipmapMode=RenderMipmapMode::NEAREST;
    sd.addressU=sd.addressV=sd.addressW=RenderTextureAddressMode::CLAMP;sd.maxLOD=0;
    auto sampler=dev->createSampler(sd);auto samplers=dev->createDescriptorSet(sets[3]);samplers->setSampler(0,sampler.get());samplers->setSampler(1,sampler.get());
    auto floats=dev->createBuffer(RenderBufferDesc::UploadBuffer(8192,RenderBufferFlag::CONSTANT));
    auto shared=dev->createBuffer(RenderBufferDesc::UploadBuffer(1024,RenderBufferFlag::CONSTANT));
    float* fc=static_cast<float*>(floats->map());if(!fc)return false;for(unsigned i=0;i<2048;++i)fc[i]=.5f;if(!FinishUpload(floats.get(),8192))return false;
    eot::nx::deko::SharedWords source{},packed{};
    for(unsigned i=0;i<16;++i){source[i]=i;source[64+i]=1;}
#ifdef EOT_VALIDATION_NVK
    packed=source;
#else
    if(!eot::nx::deko::PackSharedWords(source,packed))return false;
#endif
    auto* sc=static_cast<uint32_t*>(shared->map());if(!sc)return false;std::memset(sc,0,1024);std::memcpy(sc,packed.data(),sizeof(packed));if(!FinishUpload(shared.get(),1024))return false;
#ifdef EOT_VALIDATION_NVK
    std::array<std::unique_ptr<RenderDescriptorSet>,3> constants;
    for(unsigned i=0;i<3;++i){constants[i]=dev->createDescriptorSet(sets[5+i]);constants[i]->setBuffer(0,i<2?floats.get():shared.get(),i<2?8192:944);}
#endif
#ifndef EOT_VALIDATION_NVK
    auto verify=dev->createBuffer(RenderBufferDesc::ReadbackBuffer(4096,RenderBufferFlag::STORAGE));
    auto* verifyWords=static_cast<uint32_t*>(verify->map());if(!verifyWords)return false;*verifyWords=0;verify->unmap();
#endif
    auto queries=dev->createQueryPool(2);eot::nx::FpsMeter meter;PadState pad;padConfigureInput(1,HidNpadStyleSet_NpadStandard);padInitializeDefault(&pad);
    unsigned phase=0,mode=0,count=0;bool verifyOk=true;double gpuSum=0;uint64_t start=armGetSystemTick();
    std::puts("[eot_dk] BEGIN dummy-input shader test; A next shader, X query/table/verify (deko3d), B clear, + exit. FPS counts submissions.");
    while(appletMainLoop()){
        padUpdate(&pad);const auto down=padGetButtonsDown(&pad);if(down&HidNpadButton_Plus)break;
        if(down&(HidNpadButton_A|HidNpadButton_B)){phase=down&HidNpadButton_B?2:(phase+1)%2;count=0;gpuSum=0;start=armGetSystemTick();}
#ifndef EOT_VALIDATION_NVK
        if(down&HidNpadButton_X){mode=(mode+1)%3;count=0;gpuSum=0;start=armGetSystemTick();}
#endif
        unsigned image=0;if(!swap->acquireTexture(acquired.get(),&image))return false;
        cmd->begin();cmd->setFramebuffer(frames[image].get());cmd->setViewports(RenderViewport(0,0,1280,720,0,1));cmd->setScissors(RenderRect(0,0,1280,720));
        cmd->clearColor(0,RenderColor(.05f,.08f,.12f,1));cmd->setGraphicsPipelineLayout(layout.get());
        cmd->resetQueryPool(queries.get(),0,2);cmd->writeTimestamp(queries.get(),0);
        if(phase<2){cmd->setPipeline(pipelines[mode*2+phase].get());cmd->setGraphicsDescriptorSet(textures.get(),0);cmd->setGraphicsDescriptorSet(samplers.get(),3);
#ifdef EOT_VALIDATION_NVK
            for(unsigned i=0;i<3;++i)cmd->setGraphicsDescriptorSet(constants[i].get(),5+i);
#else
            Deko3DBindUniform(cmd.get(),0,floats->getDeviceAddress(),8192);Deko3DBindUniform(cmd.get(),1,floats->getDeviceAddress(),8192);
            Deko3DBindUniform(cmd.get(),2,shared->getDeviceAddress(),944);
            if(mode==2)Deko3DBindMemExport(cmd.get(),verify.get());
#endif
            cmd->drawInstanced(3,1,0,0);}
        cmd->writeTimestamp(queries.get(),1);
#ifndef EOT_VALIDATION_NVK
        if(mode==2)dkCmdBufBarrier(static_cast<Deko3DCommandList*>(cmd.get())->cmd,DkBarrier_Full,DkInvalidateFlags_L2Cache);
#endif
        Hud(cmd.get(),1280,720,meter);
        Text(cmd.get(),phase==0?"SHADER 1":phase==1?"SHADER 2":"CLEAR",60);Text(cmd.get(),mode==0?"QUERY":mode==1?"TABLE":"VERIFY",84);Text(cmd.get(),"A NEXT  X MODE  B CLEAR  + EXIT",108);
        cmd->barriers(RenderBarrierStage::NONE,RenderTextureBarrier(swap->getTexture(image),RenderTextureLayout::PRESENT));cmd->end();
        const RenderCommandList* list=cmd.get();RenderCommandSemaphore* wait=acquired.get();RenderCommandSemaphore* signal=finished[image].get();
        q->executeCommandLists(&list,1,&wait,1,&signal,1,fence.get());q->waitForCommandFence(fence.get());
#ifdef EOT_VALIDATION_NVK
        queries->queryResults();
#else
        queries->queryResults(2);
        if(mode==2&&phase<2){
            const auto* flag=static_cast<volatile uint32_t*>(verify->map());const bool bad=*flag!=0;verify->unmap();
            if(bad){Log("TXQ VERIFY FAILED: GPU texture size differs from descriptor table");verifyOk=false;break;}
            if(count==0)std::printf("[eot_dk] txq_verify shader=%s mismatch=0 readback=1\n",validationShaders[phase+1].name);
        }
#endif
        const auto* result=queries->getResults();gpuSum+=double(result[1]-result[0])*1.627/1e6;
        const bool ok=swap->present(image,&signal,1);meter.Presented(armGetSystemTick(),1000.0/armGetSystemTickFreq(),ok);if(!ok)return false;
        if(++count%120==0){const double seconds=double(armGetSystemTick()-start)/armGetSystemTickFreq();
            std::printf("[eot_dk] backend=%s shader=%s mode=%s draws=%u gpu_ms=%.3f submitted_fps=%.2f width=1280 height=720 source=1280x720 dummy=1\n",Backend,phase<2?validationShaders[phase+1].name:"clear",mode==0?"query":mode==1?"table":"verify",count,gpuSum/count,count/seconds);std::fflush(stdout);}
        if(count%120==0)Clocks();
#ifndef EOT_VALIDATION_NVK
        if(Deko3DDeviceLost(dev.get()))return false;
#endif
    }
    q->waitForCommandFence(fence.get());
#ifdef EOT_VALIDATION_NVK
    if(vkDeviceWaitIdle(static_cast<VulkanDevice*>(dev.get())->vk)!=VK_SUCCESS)return false;
#else
    dkQueueWaitIdle(static_cast<Deko3DDevice*>(dev.get())->queue);
#endif
#ifndef EOT_VALIDATION_NVK
    SetDeko3DShaderCache({},{});
#endif
    Log("normal exit");return verifyOk;
}
}
int main(int argc,char** argv){
    std::filesystem::path folder=std::string("sdmc:/switch/eot-gpu-")+Backend;
    if(argc>0&&argv&&argv[0]&&*argv[0])folder=std::filesystem::path(argv[0]).parent_path();
    std::error_code ec;std::filesystem::create_directories(folder,ec);
    std::freopen((folder/(std::string("eot-gpu-")+Backend+".log")).string().c_str(),"w",stdout);std::setvbuf(stdout,nullptr,_IOLBF,0);
    std::freopen((folder/(std::string("eot-gpu-")+Backend+"-stderr.log")).string().c_str(),"w",stderr);std::setvbuf(stderr,nullptr,_IOLBF,0);
    std::printf("EOT GPU validation 0.1.1; backend=%s application_type=%d; no clock requests; dummy shader inputs\n",Backend,int(appletGetAppletType()));std::fflush(stdout);
    const auto type=appletGetAppletType();
    bool ok=false;
    if(type==AppletType_Application||type==AppletType_SystemApplication)ok=Run();
    else std::puts("[eot_dk] Application mode required: use R title override.");
    std::printf("[eot_dk] result=%s\n",ok?"PASS":"FAIL");std::fflush(stdout);std::fflush(stderr);
    fsync(fileno(stdout));fsync(fileno(stderr));return ok?0:1;
}
