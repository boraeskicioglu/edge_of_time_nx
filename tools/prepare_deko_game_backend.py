"""Separate game backend; retains the hardware-validated 0.1.1 backend intact."""
from pathlib import Path
import argparse
import hashlib
from prepare_deko_backend import ROOT, PINS, adapt, replace


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);args=ap.parse_args()
    name=args.output.name
    source=ROOT/'sources/research/sa2-deko/app/thirdparty/plume'/name
    if hashlib.sha256(source.read_bytes()).hexdigest()!=PINS[name]:raise ValueError('changed pinned Plume '+name)
    text=source.read_text(encoding='utf-8')
    if name=='plume_deko3d_commands.cpp':
        text=replace(text,'dkCmdBufAddMemory(cmd, memory[memoryUsed].first, 0, memory[memoryUsed].second);',
            'dkCmdBufAddMemory(cmd, memory[memoryUsed].first, 0, memory[memoryUsed].second - 256);')
        text=replace(text,'if (count)\n            dkCmdBufBindVtxBuffers(cmd, startSlot, extents, count);',
            'for (uint32_t i = 0; i < count; ++i)\n            dkCmdBufBindVtxBuffers(cmd, startSlot + i, extents + i, 1);')
        text=replace(text,'std::max<size_t>(minimum, CommandBlockSize)', 'std::max<size_t>(minimum + 256, CommandBlockSize)')
    text=adapt(name,text)
    if name=='plume_deko3d.h':
        text=replace(text,'#include "plume_render_interface.h"','#include "plume_render_interface.h"\n#include "lazy_glsl.h"\n#include "shader_specialization.h"')
        text=replace(text,'        std::string glsl;','        std::shared_ptr<eot::nx::deko::LazyGlsl> glsl;')
        text=replace(text,'        std::vector<uint8_t> defaultDksh;',
            '        std::vector<uint8_t> defaultDksh;\n        uint64_t defaultSourceHash = 0;\n        uint32_t guestSpecMask = UINT32_MAX;')
        text+='\nnamespace plume { void Deko3DShaderSetGlslLoader(RenderShader*, std::function<std::string()>); void Deko3DShaderSetGuestSpecMask(RenderShader*, uint32_t); }\n'
        text=replace(text,'    struct Deko3DOptions {','    struct Deko3DOptions {\n        bool shaderStageBinds = true;')
        text=replace(text,'        const DkShader *boundShaders[3] = {};','        const DkShader *boundShaders[3] = {};\n        bool shaderStagesKnown = false;')
        text=replace(text,'        uint64_t descriptorEpoch = 0;', '''        uint64_t descriptorEpoch = 0;
        uint64_t shaderEpoch = 0;
        bool restartKnown = false, restartEnabled = false;
        uint32_t restartIndex = 0;''')
        text=replace(text,'        uint64_t currentEpoch() const;', '        void setPrimitiveRestart(bool enable, uint32_t index);')
    elif name=='plume_deko3d_commands.cpp':
        text='#include "stage_binding.h"\n'+text
        text=replace(text,'        boundShaders[0] = boundShaders[1] = boundShaders[2] = nullptr;',
            '        boundShaders[0] = boundShaders[1] = boundShaders[2] = nullptr;\n        shaderStagesKnown = false;')
        text=replace(text,'        descriptorEpoch = 0;', '        restartKnown = false;')
        text=replace(text,'        descriptorEpoch = currentEpoch();', '''        descriptorEpoch = device->descriptorEpoch.load(std::memory_order_acquire);
        shaderEpoch = device->codeEpoch.load(std::memory_order_acquire);''')
        start=text.index('    // Descriptors written and shader code loaded so far')
        end=text.index('    void Deko3DCommandList::end()',start)
        text=text[:start]+text[end:]
        start=text.index('        const uint64_t epoch = currentEpoch();')
        end=text.index('\n    }',start)
        text=text[:start]+'''        const uint64_t descriptors = device->descriptorEpoch.load(std::memory_order_acquire);
        const uint64_t shaders = device->codeEpoch.load(std::memory_order_acquire);
        uint32_t invalidate = 0;
        if (descriptors != descriptorEpoch) invalidate |= DkInvalidateFlags_Descriptors;
        if (shaders != shaderEpoch) invalidate |= DkInvalidateFlags_Shader;
        if (invalidate) {
            if (pendingBarrier) {
                pendingBarrierInvalidate |= invalidate;
                flushBarriers();
            } else {
                dkCmdBufBarrier(cmd, DkBarrier_None, invalidate);
            }
        }
        descriptorEpoch = descriptors;
        shaderEpoch = shaders;'''+text[end:]
        text=replace(text,'''        if (sharedWords) {
            sharedCpu = sharedWords;
            sharedBase = addr;
            sharedSize = sharedWordsSize;
        } else if (!sharedCpu || addr < sharedBase || addr >= sharedBase + sharedSize) {''',
            '''        if (!sharedWords && (!sharedCpu || addr < sharedBase || addr >= sharedBase + sharedSize)) {''')
        text=replace(text,'''        const uint8_t *words = sharedCpu + (addr - sharedBase);
        const uint32_t limit = uint32_t(sharedBase + sharedSize - addr);''',
            '''        const uint8_t *words = sharedWords ? sharedWords : sharedCpu + (addr - sharedBase);
        const uint32_t limit = sharedWords ? sharedWordsSize : uint32_t(sharedBase + sharedSize - addr);''')
        text=replace(text,'''        if (!cpu)
            cl->sharedCpu = nullptr;  // looked up again where the bound buffer is
''','')
        text=replace(text,'    void Deko3DCommandList::drawInstanced(','''    void Deko3DCommandList::setPrimitiveRestart(bool enable, uint32_t index) {
        if (!restartKnown || enable != restartEnabled || (enable && index != restartIndex)) {
            dkCmdBufSetPrimitiveRestart(cmd, enable, index);
            restartKnown = true;
            restartEnabled = enable;
            restartIndex = index;
        }
    }

    void Deko3DCommandList::drawInstanced(''')
        text=replace(text,'        dkCmdBufSetPrimitiveRestart(cmd, false, 0);','        setPrimitiveRestart(false, 0);')
        text=replace(text,'        dkCmdBufSetPrimitiveRestart(cmd, strip, restart);','        setPrimitiveRestart(strip, restart);')
        text=replace(text,'''        if (want[0] != boundShaders[0] || want[1] != boundShaders[1] || want[2] != boundShaders[2]) {
            dkCmdBufBindShaders(cmd, DkStageFlag_GraphicsMask, p->shaders, p->shaderCount);''','''        const uint32_t changed = eot::nx::deko::ChangedShaderStages(shaderStagesKnown, boundShaders, want);
        if (changed) {
            if (!shaderStagesKnown || !Deko3DGetOptions().shaderStageBinds) {
                // First bind also disables all absent graphics stages.
                dkCmdBufBindShaders(cmd, DkStageFlag_GraphicsMask, p->shaders, p->shaderCount);
            } else {
                constexpr uint32_t flags[3] = {DkStageFlag_Vertex,DkStageFlag_Geometry,DkStageFlag_Fragment};
                const DkShader* shaders[3];uint32_t count=0,mask=0;
                for (unsigned i=0;i<3;++i) if (changed & (1u<<i)) {
                    mask |= flags[i];
                    if (want[i]) shaders[count++]=want[i]; // absent changed stages are disabled by the mask
                }
                dkCmdBufBindShaders(cmd,mask,shaders,count);
            }
            shaderStagesKnown = true;''')
    elif name=='plume_deko3d.cpp':
        text=replace(text,'''        if (t == nullptr || !t->valid) {
            memset(d, 0, sizeof(*d));
        }''','''        if (t == nullptr || !t->valid) {
            memset(d, 0, sizeof(*d));
            const uint32_t id = descriptorIndex - imageFirst;
            if (id < imageSizes.size()) imageSizes[id] = {};
        }''')
        text=replace(text,'        shader->glsl.assign(glsl, header.glslSize);',
            '''        shader->glsl = std::make_shared<eot::nx::deko::LazyGlsl>(std::string(glsl, header.glslSize));
        const auto heldText = shader->glsl->Acquire();
        const std::string &shaderText = *heldText;
        shader->defaultSourceHash = fnv1a64(shaderText.data(), shaderText.size());''')
        start=text.index('    std::unique_ptr<RenderShader> Deko3DDevice::createShader(')
        end=text.index('    void Deko3DDevice::compileWorker()',start)
        part=text[start:end].replace('parseUsage(shader->glsl)','parseUsage(shaderText)').replace('parseSpecDefaults(shader->glsl)','parseSpecDefaults(shaderText)')
        part=part.replace('shader->glsl.find(', 'shaderText.find(').replace('shader->glsl.c_str()', 'shaderText.c_str()')
        part+='''    void Deko3DShaderSetGuestSpecMask(RenderShader *shader, uint32_t mask) {
        static_cast<Deko3DShader *>(shader)->guestSpecMask = mask;
    }
    void Deko3DShaderSetGlslLoader(RenderShader *shader, std::function<std::string()> loader) {
        auto *s = static_cast<Deko3DShader *>(shader);
        if (s && s->glsl) s->glsl->SetLoader(std::move(loader));
    }

'''
        text=text[:start]+part+text[end:]
        text=replace(text,'''                if (specConstants[i].index == d.id && specConstants[i].value != d.value) {''',
            '''                const uint32_t value = eot::nx::deko::ShaderSpecValue(d.id, specConstants[i].value, shader->guestSpecMask);
                if (specConstants[i].index == d.id && value != d.value) {''')
        text=replace(text,'d.id, specConstants[i].value);','d.id, value);')
        text=replace(text,'specKey = mixHash(specKey, &specConstants[i].value, sizeof(uint32_t));',
            'specKey = mixHash(specKey, &value, sizeof(value));')
        text=replace(text,'''            if (!have) {
                std::string log;''','''            if (!have) {
                static std::atomic<uint32_t> misses{0};
                const uint32_t n = ++misses;
                if (n <= 32 || (n & (n - 1)) == 0)
                    logf("archive miss %u: shader=%s key=%016" PRIx64 " mask=%u defines=%s", n,
                        shader->name.c_str(), key, shader->guestSpecMask, defines.c_str());
                std::string log;''')
        # A packaged default already has DKSH and a source hash from creation.
        # It does not need to unpack/copy GLSL again merely to find that variant.
        a=text.index("        // The variant's text:",text.index('Deko3DDevice::loadVariant('))
        b=text.index('        Deko3DShaderVariant *variant = nullptr;',a)
        text=text[:a]+'''        std::string source;
        uint64_t key = shader->defaultSourceHash;
        if (!defines.empty()) {
            const auto heldText = shader->glsl->Acquire();
            if (!heldText) { logf("shader GLSL archive load failed"); return nullptr; }
            const std::string &shaderText = *heldText;
            const size_t nl = shaderText.find('\\n');
            if (nl == std::string::npos) return nullptr;
            source.reserve(shaderText.size() + defines.size());
            source.append(shaderText, 0, nl + 1);
            source += defines;
            source.append(shaderText, nl + 1, std::string::npos);
            key = fnv1a64(source.data(), source.size());
        }
'''+text[b:]
        text=replace(text,'''                std::string log;
                if (!compile(shader->stage, source, dksh, log)) {''','''                std::string log;
                if (source.empty()) {
                    const auto heldText = shader->glsl->Acquire();
                    if (!heldText) { logf("shader GLSL archive load failed"); return nullptr; }
                    source = *heldText;
                }
                if (!compile(shader->stage, source, dksh, log)) {''')
        text=replace(text,'        if (texSizeBlock)\n            destroyBlock(texSizeBlock);',
            '        eot::nx::deko::LazyGlsl::ClearRecent();\n        if (texSizeBlock)\n            destroyBlock(texSizeBlock);')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    if not args.output.exists() or args.output.read_text(encoding='utf-8')!=text:
        args.output.write_text(text,encoding='utf-8',newline='\n')


if __name__=='__main__':main()
