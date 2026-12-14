// SPDX-License-Identifier: GPL-3.0-or-later
#include "shader_uniforms.h"
#include "shared_abi.h"
#include "constant_file.h"
#include "gpu/device.h"
#include "gpu/render_thread.h"
#include "core/logging.h"
#include <plume_deko3d.h>
#include <rex/cvar.h>
#include <array>
#include <algorithm>
#include <cstring>
#include <map>
#include <tuple>

REXCVAR_DEFINE_BOOL(eot_switch_shader_ubo,true,"EdgeOfTime/Switch","Deko3d requires uniform constant files")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
namespace eot::nx {
namespace {
using Key=std::tuple<const plume::RenderBuffer*,uint64_t,uint64_t,unsigned>;
std::array<std::map<Key,eot::gpu::UploadAlloc>,eot::gpu::kNumFrames> slots;
bool Expand(eot::gpu::VideoState& state,const eot::gpu::UploadAlloc& input,
            unsigned kind,eot::gpu::UploadAlloc& output) {
    if (!input.buffer || !input.cpu || !input.size || !input.gpuVa || input.gpuVa%256) return false;
    const auto* buffer=static_cast<const plume::Deko3DBuffer*>(input.buffer);
    if (input.offset>buffer->desc.size || input.size>buffer->desc.size-input.offset) return false;
    const uint64_t bytes=kind==2 ? sizeof(deko::SharedWords) : deko::FloatFileCapacity;
    if (input.size==bytes) {output=input;return true;}
    if (kind==2 || input.size>bytes) return false;
    // Short velocity snapshots still need padding in the recording slot.
    auto& cache=slots[state.recording_slot()];
    const Key key{input.buffer,input.offset,input.size,kind};
    if (auto it=cache.find(key);it!=cache.end()) {output=it->second;return true;}
    if (!eot::gpu::UploadAllocate(bytes,256,&output)) return false;
    if(!deko::PadFloatFile(output.cpu,bytes,input.cpu,input.size))return false;
    state.perf.constant_bytes+=bytes;
    cache.emplace(key,output);return true;
}
}
bool ShaderUniformEnabled(){return true;}
bool ShaderUniformInit(eot::gpu::VideoState&){
    EOT_INFO("[deko_uniforms] all draws: VS=0 PS=1 shared=2; capacity 8192/8192/944; snapshot sampler copy");return true;
}
bool ShaderUniformBind(eot::gpu::VideoState& state,const eot::gpu::UploadAlloc& vs,
                       const eot::gpu::UploadAlloc& ps,const eot::gpu::UploadAlloc& shared){
    const eot::gpu::UploadAlloc* source[]{&vs,&ps,&shared};
    for(unsigned slot=0;slot<3;++slot){
        eot::gpu::UploadAlloc data;
        if(!Expand(state,*source[slot],slot,data)){
            EOT_ERROR("[deko_uniforms] invalid snapshot at slot {}",slot);return false;
        }
        plume::Deko3DBindUniform(state.command_list,slot,data.gpuVa,slot==2?944:8192);
    }
    return true;
}
void ShaderUniformBeginCommandList(){}
void ShaderUniformResetFrame(uint32_t slot){if(slot<slots.size())slots[slot].clear();}
void ShaderUniformShutdown(){for(auto& slot:slots)slot.clear();}
}
