"""Checked local adapters over the pinned MIT Plume deko3d implementation."""
from pathlib import Path
import argparse, hashlib
ROOT=Path(__file__).resolve().parents[1]
PINS={'plume_deko3d_commands.cpp':'376b2fbd005e2551bbfc115be63c73e4d5b3c5a6b839931215ae3e0b35337b88',
      'plume_deko3d.cpp':'25223c06b131e41e5336a901712f3b443b962edfae08e33bf5dd67ed7743c19f',
      'plume_deko3d.h':'663a53c935272f38e7cfaa6e164dfa3b2a791194291472b43cc59db18deaf89b'}

def replace(text,old,new):
    if text.count(old)!=1:raise ValueError('Changed deko adapter anchor '+old[:100])
    return text.replace(old,new)

def adapt(name,text):
    if name=='plume_deko3d.h':
        text=replace(text,'#include <thread>','#include <thread>\n#include <pthread.h>')
        return replace(text,'std::thread compileThread;',
            'pthread_t compileThread{};\n        bool compileThreadStarted = false;')
    if name=='plume_deko3d.cpp':
        text=replace(text,'pthread_detach(thread);','compileThread = thread;\n        compileThreadStarted = true;')
        text=replace(text,'''        {
            std::unique_lock<std::mutex> lock(compileMutex);
            compileDone.wait_for(lock, std::chrono::seconds(2), [this] { return !compilerReady; });
        }''','''        // The compiler's stack and this device outlive the worker, including
        // shutdown during its initial self-test. Horizon has no pthread_detach.
        if (compileThreadStarted) {
            pthread_join(compileThread, nullptr);
            compileThreadStarted = false;
        }''')
        text=replace(text,'        if (zeroBlock)\n            destroyBlock(zeroBlock);',
            '        if (texSizeBlock)\n            destroyBlock(texSizeBlock);\n        if (zeroBlock)\n            destroyBlock(zeroBlock);')
        text=replace(text,'        p->multisample.alphaToCoverageEnable = desc.alphaToCoverageEnabled;',
            '''        p->multisample.alphaToCoverageEnable = desc.alphaToCoverageEnabled;
        // renut-nx / SASRT: deterministic standard sample positions, no fixed
        // alpha-to-coverage dither grid (the baseline Vulkan state has none).
        p->multisample.alphaToCoverageDither = false;
        if (p->multisample.mode != DkMsMode_1x)
            dkMultisampleStateSetLocations(&p->multisample, nullptr, 0);''')
        return text
    text=replace(text,'''        if (Deko3DGetOptions().zcull && (dst->desc.flags & RenderTextureFlag::DEPTH_TARGET))
            flushBarriers();
            dkCmdBufBarrier(cmd, DkBarrier_None, DkInvalidateFlags_Zcull);''','''        if (Deko3DGetOptions().zcull && (dst->desc.flags & RenderTextureFlag::DEPTH_TARGET)) {
            flushBarriers();
            dkCmdBufBarrier(cmd, DkBarrier_None, DkInvalidateFlags_Zcull);
        }''')
    text=replace(text,'        dkCmdBufDrawIndexed(cmd, graphicsPipeline->primitive, indexCount, instanceCount, startIndex, baseVertex, startInstance);',
        '''        const DkPrimitive primitive = graphicsPipeline->primitive;
        const bool strip = primitive == DkPrimitive_TriangleStrip || primitive == DkPrimitive_LineStrip;
        const uint32_t restart = boundIndexFormat == DkIdxFormat_Uint32 ? 0xFFFFFFFFu :
                                 boundIndexFormat == DkIdxFormat_Uint8 ? 0xFFu : 0xFFFFu;
        dkCmdBufSetPrimitiveRestart(cmd, strip, restart);
        dkCmdBufDrawIndexed(cmd, primitive, indexCount, instanceCount, startIndex, baseVertex, startInstance);''')
    text=replace(text,'        dkCmdBufDraw(cmd, graphicsPipeline->primitive, vertexCount, instanceCount, startVertex, startInstance);',
        '        dkCmdBufSetPrimitiveRestart(cmd, false, 0);\n        dkCmdBufDraw(cmd, graphicsPipeline->primitive, vertexCount, instanceCount, startVertex, startInstance);')
    return text

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    name=a.output.name
    source=ROOT/'sources/research/sa2-deko/app/thirdparty/plume'/name
    if hashlib.sha256(source.read_bytes()).hexdigest()!=PINS[name]: raise ValueError('unreviewed deko3d backend '+name)
    text=source.read_text(encoding='utf-8')
    # NFSMW's console-proven deko3d 0.5.0 command reservation workaround:
    # BindVtxBuffers reserves 5*N words but writes 6*N. Keep an unused tail and
    # emit a single stream per call. The installed libdeko3d remains untouched.
    if name=='plume_deko3d_commands.cpp':
        text=replace(text,'dkCmdBufAddMemory(cmd, memory[memoryUsed].first, 0, memory[memoryUsed].second);',
            'dkCmdBufAddMemory(cmd, memory[memoryUsed].first, 0, memory[memoryUsed].second - 256);')
        text=replace(text,'if (count)\n            dkCmdBufBindVtxBuffers(cmd, startSlot, extents, count);',
            'for (uint32_t i = 0; i < count; ++i)\n            dkCmdBufBindVtxBuffers(cmd, startSlot + i, extents + i, 1);')
    # Include the slack in the requested allocation, including a callback's
    # unusual minimum larger than the normal chunk size.
        text=replace(text,'std::max<size_t>(minimum, CommandBlockSize)', 'std::max<size_t>(minimum + 256, CommandBlockSize)')
    text=adapt(name,text)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    if not a.output.exists() or a.output.read_text(encoding='utf-8')!=text:
        a.output.write_text(text,encoding='utf-8',newline='\n')
if __name__=='__main__':main()
