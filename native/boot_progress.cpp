// SPDX-License-Identifier: GPL-3.0-or-later
#include "boot_progress.h"
#include "boot_progress_geometry.h"
#include "gpu/device.h"
#include "core/logging.h"
#include <rex/cvar.h>
#include <chrono>
#include <memory>
#include <mutex>
REXCVAR_DEFINE_INT32(eot_switch_prewarm_budget_ms,6000,"EdgeOfTime/Switch","Startup prewarm time budget checked between pipelines; zero is unlimited")
 .range(0,60000).lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
namespace eot::nx {
namespace {
using Clock=std::chrono::steady_clock;
struct BootProgress {
    bool active=false,submitted=false,expired=false,screen_failed=false;
    Clock::time_point begin{},last_screen{},last_log{};
    PrewarmBudget budget;
    std::unique_ptr<plume::RenderCommandList> cmd;
    std::unique_ptr<plume::RenderCommandFence> fence;
    std::unique_ptr<plume::RenderCommandSemaphore> acquire;
} boot;
void Wait() {
    if(boot.submitted) {eot::gpu::state().queue->waitForCommandFence(boot.fence.get());boot.submitted=false;}
}
bool Draw(std::uint32_t completed,std::uint64_t elapsed) {
    auto& s=eot::gpu::state();
    if(!boot.cmd || !boot.fence || !boot.acquire || !s.ready || s.shutting_down.load())return false;
    std::lock_guard lock(s.mutex);
    Wait();std::uint32_t image=0;
    if(!s.swap_chain->acquireTexture(boot.acquire.get(),&image) || image>=s.swap_framebuffers.size() || image>=s.render_semaphores.size())return false;
    auto* back=s.swap_chain->getTexture(image);auto* cmd=boot.cmd.get();
    cmd->begin();
    plume::RenderTextureBarrier rt(back,plume::RenderTextureLayout::COLOR_WRITE);
    cmd->barriers(plume::RenderBarrierStage::GRAPHICS,&rt,1);
    cmd->setFramebuffer(s.swap_framebuffers[image].get());
    cmd->clearColor(0,plume::RenderColor(0.025f,0.035f,0.055f,1));
    const auto geometry=BuildBootProgress(s.swap_chain->getWidth(),s.swap_chain->getHeight(),completed,elapsed,boot.budget.limit_ms);
    std::array<plume::RenderRect,1024> ink;
    for(unsigned i=0;i<geometry.count;++i){const auto&r=geometry.ink[i];ink[i]=plume::RenderRect(r.left,r.top,r.right,r.bottom);}
    if(geometry.count)cmd->clearColor(0,plume::RenderColor(.8f,.9f,1,1),ink.data(),geometry.count);
    plume::RenderTextureBarrier present(back,plume::RenderTextureLayout::PRESENT);
    cmd->barriers(plume::RenderBarrierStage::GRAPHICS,&present,1);
    cmd->end();
    const plume::RenderCommandList* lists[]{cmd};plume::RenderCommandSemaphore* wait[]{boot.acquire.get()};
    // Per-image render semaphores belong to VideoState and outlive presentation
    // on the window. They are reused only when that same image is acquired.
    plume::RenderCommandSemaphore* signal[]{s.render_semaphores[image].get()};
    s.queue->executeCommandLists(lists,1,wait,1,signal,1,boot.fence.get());boot.submitted=true;
    return s.swap_chain->present(image,signal,1);
}
}
void BeginBootProgress() {
    boot={};boot.active=true;boot.begin=boot.last_log=Clock::now();
    boot.budget.limit_ms=static_cast<std::uint64_t>(REXCVAR_GET(eot_switch_prewarm_budget_ms));
    auto& s=eot::gpu::state();
    boot.cmd=s.queue->createCommandList();boot.fence=s.device->createCommandFence();boot.acquire=s.device->createCommandSemaphore();
    boot.screen_failed=!Draw(0,0);boot.last_screen=Clock::now();
    EOT_INFO("[nx_boot] preparing pipelines; budget_ms={} screen={} (budget checked between driver calls)",boot.budget.limit_ms,!boot.screen_failed);
}
bool PrewarmContinue(std::uint32_t completed) {
    if(!boot.active)return true;
    const auto now=Clock::now();const auto elapsed=std::chrono::duration_cast<std::chrono::milliseconds>(now-boot.begin).count();
    if(!boot.budget.Continue(static_cast<std::uint64_t>(elapsed))) {
        boot.expired=true;
        EOT_INFO("[nx_boot] prewarm budget reached after {} rows and {} ms; remaining pipelines built on demand",completed,elapsed);
        return false;
    }
    if(!boot.screen_failed && now-boot.last_screen>=std::chrono::milliseconds(250)) {
        boot.screen_failed=!Draw(completed,elapsed);boot.last_screen=Clock::now();
    }
    if(now-boot.last_log>=std::chrono::seconds(2)) {
        EOT_INFO("[nx_boot] prewarm progress rows={} elapsed_ms={}",completed,elapsed);boot.last_log=now;
    }
    return true;
}
void EndBootProgress() {
    if(!boot.active)return;
    Wait();boot.cmd.reset();boot.fence.reset();boot.acquire.reset();boot.active=false;
    EOT_INFO("[nx_boot] startup prewarm finished; partial={} (startup presents excluded from game FPS)",boot.expired);
}
}
