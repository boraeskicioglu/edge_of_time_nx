"""Adapt Ultimate Base (Port 526) Plume to EOT's archives and libnx toolchain."""
import argparse
from pathlib import Path
from prepare_deko_backend import replace

def adapt_header(text):
    text=replace(text,'#include "plume_render_interface.h"',
        '#include "plume_render_interface.h"\n#include "shader_specialization.h"\n#include <pthread.h>')
    text=replace(text,'struct Deko3DShader : RenderShader {','struct Deko3DShader : RenderShader {\n        uint32_t guestSpecMask = UINT32_MAX;')
    text=replace(text,'        std::thread compileThread;', '''        pthread_t compileThread{};
        pthread_t spareThread{};
        bool compileThreadStarted = false;
        bool spareThreadStarted = false;''')
    text=replace(text,'    struct Deko3DOptions {','    struct Deko3DOptions {\n        bool shaderStageBinds = true;')
    return text+'''
namespace plume {
void Deko3DShaderSetGuestSpecMask(RenderShader*, uint32_t);
}
'''

def adapt_device(text):
    # libnx's pthread_detach isn't available on the EOT toolchain.
    text=replace(text,'        pthread_detach(thread);\n        logf("device ready:',
        '        compileThread = thread;\n        compileThreadStarted = true;\n        logf("device ready:')
    text=replace(text,'''            if (spareRunning)
                pthread_detach(thread);
            else
                logf("image heap: the spare-chunk thread did not start");''','''            if (spareRunning) {
                spareThread = thread;
                spareThreadStarted = true;
            } else {
                logf("image heap: the spare-chunk thread did not start");
            }''')
    text=replace(text,'''            spareDone.wait_for(lock, std::chrono::seconds(2), [this] { return !spareRunning; });
        }''','''        }
        if (spareThreadStarted) pthread_join(spareThread, nullptr);''')
    text=replace(text,'''        {
            std::unique_lock<std::mutex> lock(compileMutex);
            compileDone.wait_for(lock, std::chrono::seconds(2), [this] { return !compilerReady; });
        }''','''        if (compileThreadStarted) pthread_join(compileThread, nullptr);''')
    text=replace(text,'        if (zeroBlock)\n            destroyBlock(zeroBlock);',
        '        if (texSizeBlock)\n            destroyBlock(texSizeBlock);\n        if (zeroBlock)\n            destroyBlock(zeroBlock);')
    text=replace(text,'    void Deko3DShaderSetGlslLoader(',
        '''    void Deko3DShaderSetGuestSpecMask(RenderShader *shader, uint32_t mask) {
        static_cast<Deko3DShader *>(shader)->guestSpecMask = mask;
    }

    void Deko3DShaderSetGlslLoader(''')
    text=replace(text,'        return (id >= 1000 && id <= 1255) || id == 900 || id == 901 || id == 903 || id == 904 || id == 905 || id == 906 ||',
        '        return id == 1 || id == 2 || id == 950 || id == 951 || (id >= 1000 && id <= 1255) || id == 900 || id == 901 || id == 903 || id == 904 || id == 905 || id == 906 ||')
    a=text.index('    const DkShader *Deko3DDevice::loadVariant(')
    b=text.index('    // ---- samplers',a)
    body=replace(text[a:b],'                if (specConstants[i].index == d.id && specConstants[i].value != d.value) {',
        '''                const uint32_t value = eot::nx::deko::ShaderSpecValue(d.id, specConstants[i].value, shader->guestSpecMask);
                if (specConstants[i].index == d.id && value != d.value) {''')
    body=replace(body,'d.id, specConstants[i].value);','d.id, value);')
    body=replace(body,'mixHash(specKey, &specConstants[i].value, sizeof(uint32_t));','mixHash(specKey, &value, sizeof(value));')
    return text[:a]+body+text[b:]

def adapt_commands(text):
    # A multi-stream libdeko3d 0.5 bind reserves fewer command words than it emits.
    text=replace(text,'dkCmdBufAddMemory(cmd, block, 0, memoryCached[memoryCachedUsed].second);',
        'dkCmdBufAddMemory(cmd, block, 0, memoryCached[memoryCachedUsed].second - 256);')
    text=replace(text,'dkCmdBufAddMemory(cmd, memory[memoryUsed].first, 0, memory[memoryUsed].second);',
        'dkCmdBufAddMemory(cmd, memory[memoryUsed].first, 0, memory[memoryUsed].second - 256);')
    text=replace(text,'std::max<size_t>(minimum, CommandBlockSize)', 'std::max<size_t>(minimum + 256, CommandBlockSize)')
    text=replace(text,'if (count)\n                dkCmdBufBindVtxBuffers(cmd, startSlot, extents, count);',
        'for (uint32_t i = 0; i < count; ++i)\n                dkCmdBufBindVtxBuffers(cmd, startSlot + i, extents + i, 1);')
    text=replace(text,'if (boundShaders[0] == kDeko3DShadersUnknown) {',
        'if (boundShaders[0] == kDeko3DShadersUnknown || !Deko3DGetOptions().shaderStageBinds) {')
    # Guest texb bindings carry resource IDs. EOT's helper passes also read raw
    # bindless handles from push constants, outside Plume's tracked bind table.
    # A wait or image-cache drop retires the respective conservative fallback.
    text=replace(text,'    void Deko3DCommandList::barriers(RenderBarrierStages stages,',
        '''    static uint64_t eotBindlessWaitEpoch = 0;
    static uint64_t eotBindlessCacheEpoch = 0;

    void Deko3DCommandList::barriers(RenderBarrierStages stages,''')
    text=replace(text,'            bool unused = true;',
        '            bool unused = eotBindlessWaitEpoch != now;')
    text=replace(text,'''                const bool drop = !Deko3DGetOptions().trackedImageInvalidate || !t ||
                                  t->sampledEpoch == g_deko3dTexDropEpoch.load(std::memory_order_relaxed);''',
        '''                const uint64_t cacheEpoch = g_deko3dTexDropEpoch.load(std::memory_order_relaxed);
                const bool drop = !Deko3DGetOptions().trackedImageInvalidate || !t ||
                                  eotBindlessCacheEpoch == cacheEpoch || t->sampledEpoch == cacheEpoch;''')
    for method in ('drawInstanced','drawIndexedInstanced'):
        start=text.index('    void Deko3DCommandList::'+method+'(')
        end=text.index('\n    }',start)+len('\n    }')
        draw=replace(text[start:end],'        flushBarriers();','''        flushBarriers();
        if (graphicsPipeline->textures) {
            eotBindlessWaitEpoch = g_deko3dWaitEpoch.load(std::memory_order_relaxed);
            eotBindlessCacheEpoch = g_deko3dTexDropEpoch.load(std::memory_order_relaxed);
        }''')
        text=text[:start]+draw+text[end:]
    return replace(text,'dkCmdBufBindVtxBuffers(cmd, slot, extents + i, n);',
        'for (uint32_t j = 0; j < n; ++j)\n                dkCmdBufBindVtxBuffers(cmd, slot + j, extents + i + j, 1);')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args=parser.parse_args()
    source=args.base/'app/thirdparty/plume'/args.output.name
    adaptations={'plume_deko3d.h':adapt_header, 'plume_deko3d.cpp':adapt_device,
                 'plume_deko3d_commands.cpp':adapt_commands}
    result=adaptations[source.name](source.read_text(encoding='utf-8'))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    if not args.output.exists() or args.output.read_text(encoding='utf-8')!=result:
        args.output.write_text(result,encoding='utf-8',newline='\n')

if __name__=='__main__':
    main()
