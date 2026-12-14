// SPDX-License-Identifier: GPL-3.0-or-later
#include "pixel_specialization.h"
#include "postprocess_specialization.h"
#include <atomic>
#include <cstring>
#include <limits>
#include <span>
namespace eot::nx {
namespace {
using U=std::uint32_t;
std::atomic<std::uint64_t> modules{0}, sites{0}, float_pipelines{0};
std::atomic<std::uint64_t> post_modules{0}, post_sites{0}, post_selections{0};
std::atomic<U> post_last_flags{0};
struct Definition { U offset=0; };
struct Module {
    std::span<const U> words;
    std::vector<Definition> definitions;
    std::vector<U> sets, bindings;
    U shared_offset = 396;
    std::span<const U> get(U id, U opcode) const {
        if (id>=definitions.size()) return {};
        const U offset=definitions[id].offset;
        if (!offset || (words[offset]&65535)!=opcode) return {};
        return words.subspan(offset+1,(words[offset]>>16)-1);
    }
    bool integer(U type, U width) const {
        const auto a=get(type,21);
        return a.size()==3 && a[1]==width && a[2]==0;
    }
    bool constant(U id, std::uint64_t value, U width=32) const {
        const auto a=get(id,43);
        if (a.size()!=(width==64?4u:3u)) return false;
        const auto type=get(a[0],21);
        if (type.size()!=3 || type[1]!=width || type[2]>1) return false;
        const auto actual=std::uint64_t(a[2]) | (width==64?std::uint64_t(a[3])<<32:0);
        return actual==value;
    }
    // Physical pointer = push_constants.SharedConstants + 396. Reject other
    // push layouts, offsets, pointer widths and storage classes.
    bool shared_address(U id) const {
        const auto load=get(id,61);
        if (load.size()!=3 || !integer(load[0],64)) return false;
        const auto chain=get(load[2],65);
        if (chain.size()!=4 || !constant(chain[3],2)) return false;
        const auto var=get(chain[2],59);
        if (var.size()!=3 || var[2]!=9) return false;
        const auto ptr=get(var[0],32);
        if (ptr.size()!=3 || ptr[1]!=9) return false;
        const auto structure=get(ptr[2],30);
        if (structure.size()!=4) return false;
        for (U i=1;i<4;++i) if (!integer(structure[i],64)) return false;
        bool offset=false;
        for (std::size_t i=5;i<words.size();i+=words[i]>>16)
            if ((words[i]&65535)==72 && (words[i]>>16)==5 &&
                words[i+1]==ptr[2] && words[i+2]==2 && words[i+3]==35 && words[i+4]==16) offset=true;
        return offset;
    }
    bool packed_load(U id, unsigned depth=0) const {
        if (depth>8) return false;
        const auto phi=get(id,245);
        if (!phi.empty()) {
            if (phi.size()<6 || phi.size()%2 || !integer(phi[0],32)) return false;
            for (std::size_t i=2;i<phi.size();i+=2) if (!packed_load(phi[i],depth+1)) return false;
            return true;
        }
        const auto load=get(id,61);
        if (load.size()<3 || !integer(load[0],32)) return false;
        const auto chain=get(load[2],65);
        if (!chain.empty()) {
            // EotSharedUniforms.values[24][3] = byte offset 396. A distinct
            // descriptor, component or array index must keep its runtime value.
            if (chain.size()!=6 || !constant(chain[3],0) || !constant(chain[4],shared_offset/16) || !constant(chain[5],(shared_offset%16)/4)) return false;
            const U base=chain[2];
            if (base>=sets.size() || sets[base]!=5 || bindings[base]!=2) return false;
            const auto var=get(base,59);
            if (var.size()!=3 || var[2]!=2) return false;
            const auto ptr=get(var[0],32);
            if (ptr.size()!=3 || ptr[1]!=2) return false;
            const auto structure=get(ptr[2],30);
            if (structure.size()!=2) return false;
            const auto array=get(structure[1],28);
            if (array.size()!=3 || !constant(array[2],59)) return false;
            const auto vector=get(array[1],23);
            if (vector.size()!=3 || vector[2]!=4 || !integer(vector[1],32)) return false;
            bool member=false,stride=false;
            for (std::size_t i=5;i<words.size();i+=words[i]>>16) {
                const U n=words[i]>>16,op=words[i]&65535;
                if (op==72 && n==5 && words[i+1]==ptr[2] && words[i+2]==0 && words[i+3]==35 && words[i+4]==0) member=true;
                if (op==71 && n==4 && words[i+1]==array[0] && words[i+2]==6 && words[i+3]==16) stride=true;
            }
            return member && stride;
        }
        const auto cast=get(load[2],124);
        if (cast.size()!=3) return false;
        const auto ptr=get(cast[0],32);
        if (ptr.size()!=3 || ptr[1]!=5349 || !integer(ptr[2],32)) return false;
        const auto add=get(cast[2],128);
        if (add.size()!=4 || !integer(add[0],64)) return false;
        return (constant(add[2],shared_offset,64) && shared_address(add[3])) ||
               (constant(add[3],shared_offset,64) && shared_address(add[2]));
    }
};
}
std::uint32_t PixelOutputConstant(plume::RenderFormat format, U targets, bool enabled, U layout_flags) {
    using F=plume::RenderFormat;
    // ConvertColorRenderTargetFormat maps no gamma/clamped guest format to
    // these. In particular R16G16B16A16_UNORM is deliberately excluded.
    const bool proven=format==F::R16G16B16A16_FLOAT || format==F::R16G16_FLOAT ||
                      format==F::R32_FLOAT || format==F::R32G32_FLOAT;
    // An unusual declaration can use the reserved high bits. Preserve its
    // original behaviour rather than assuming every layout uses low indices.
    if (enabled && targets && proven && !(layout_flags&0xc0000000u)) { ++float_pipelines; return 0; }
    return std::numeric_limits<U>::max();
}
bool SpecializePixelOutput(std::vector<std::uint8_t>& bytes) {
    if (bytes.size()<20 || bytes.size()%4 || bytes.size()>16*1024*1024) return false;
    std::vector<U> words(bytes.size()/4);std::memcpy(words.data(),bytes.data(),bytes.size());
    if (words[0]!=0x07230203 || words[4] || words[3]<1 || words[3]>1024*1024) return false;
    Module m{words,std::vector<Definition>(words[3]),std::vector<U>(words[3],~0u),std::vector<U>(words[3],~0u)};
    U bool_type=0,integer_type=0;std::size_t annotations=0,declarations=0;unsigned entries=0;
    std::vector<std::size_t> masks;
    for (std::size_t i=5;i<words.size();) {
        const U n=words[i]>>16,op=words[i]&65535;
        if (!n || n>words.size()-i) return false;
        const auto a=std::span<const U>(words).subspan(i+1,n-1);
        if (op==15) { if (a.size()<3 || a[0]!=4) return false; ++entries; }
        if (op==20 && a.size()==1) bool_type=a[0];
        if (!annotations && op>=19 && op<=39) annotations=i;
        if (!declarations && op==54) declarations=i;
        if (op==71 && a.size()>=2) {
            if (a[1]==1 && a.size()==3 && a[2]==1) return false; // SpecId already in use.
            if (a[0]>=words[3]) return false;
            if (a.size()==3 && a[1]==34) m.sets[a[0]]=a[2];
            if (a.size()==3 && a[1]==33) m.bindings[a[0]]=a[2];
        }
        U result=0;
        if ((op>=19 && op<=39) && !a.empty()) result=a[0];
        if ((op==43 || op==59 || op==61 || op==65 || op==124 || op==128 || op==245) && a.size()>=2) result=a[1];
        if (result) { if (result>=words[3] || m.definitions[result].offset) return false; m.definitions[result].offset=static_cast<U>(i); }
        i+=n;
    }
    if (entries!=1 || !bool_type || !annotations || !declarations || annotations>=declarations) return false;
    for (std::size_t i=declarations;i<words.size();i+=words[i]>>16) {
        const U n=words[i]>>16,op=words[i]&65535;
        if (op!=199 || n!=5) continue;
        const U type=words[i+1],source=words[i+3],mask=words[i+4];
        if (!m.integer(type,32) || (!m.constant(mask,0x80000000) && !m.constant(mask,0x40000000)) || !m.packed_load(source)) continue;
        if (integer_type && integer_type!=type) return false;
        integer_type=type;masks.push_back(i);
    }
    if (masks.empty() || masks.size()>128) return false;
    const U spec=words[3],sentinel=spec+1,enabled=spec+2;
    U next=spec+3;std::size_t mask_index=0;
    std::vector<U> output;output.reserve(words.size()+17+masks.size()*6);
    output.insert(output.end(),words.begin(),words.begin()+5);
    for (std::size_t i=5;i<words.size();i+=words[i]>>16) {
        if (i==annotations) output.insert(output.end(),{(4u<<16)|71,spec,1,1});
        if (i==declarations) {
            output.insert(output.end(),{(4u<<16)|50,integer_type,spec,~0u,
                (4u<<16)|43,integer_type,sentinel,~0u,
                (6u<<16)|52,bool_type,enabled,171,spec,sentinel});
        }
        if (mask_index<masks.size() && masks[mask_index]==i) {
            const U selected=next++;
            output.insert(output.end(),{(6u<<16)|169,integer_type,selected,enabled,spec,words[i+3]});
            output.insert(output.end(),words.begin()+i,words.begin()+i+(words[i]>>16));
            output[output.size()-2]=selected;++mask_index;
        } else output.insert(output.end(),words.begin()+i,words.begin()+i+(words[i]>>16));
    }
    output[3]=next;
    bytes.resize(output.size()*4);std::memcpy(bytes.data(),output.data(),bytes.size());
    ++modules;sites.fetch_add(masks.size());return true;
}
PixelSpecializationCounters PixelSpecializationStatistics() {return {modules.load(),sites.load(),float_pipelines.load()};}
bool PrepareGuestShader(std::vector<std::uint8_t>& bytes, bool pixel, bool enabled) {
    // The reference path must pass the original module to the driver, not
    // merely rely on the driver folding the extra specialization back out.
    if (!pixel || !enabled) return false;
    return SpecializePixelOutput(bytes);
}
bool SpecializePostprocess(std::vector<std::uint8_t>& bytes) {
    if (bytes.size()<20 || bytes.size()%4 || bytes.size()>16*1024*1024) return false;
    std::vector<U> words(bytes.size()/4);std::memcpy(words.data(),bytes.data(),bytes.size());
    if (words[0]!=0x07230203 || words[4] || words[3]<1 || words[3]>1024*1024) return false;
    Module m{words,std::vector<Definition>(words[3]),std::vector<U>(words[3],~0u),std::vector<U>(words[3],~0u)};
    m.shared_offset=336;
    U bool_type=0,spec=0;std::size_t declarations=0;unsigned entries=0;
    for (std::size_t i=5;i<words.size();) {
        const U n=words[i]>>16,op=words[i]&65535;
        if (!n || n>words.size()-i) return false;
        const auto a=std::span<const U>(words).subspan(i+1,n-1);
        if (op==15) {if(a.size()<3 || a[0]!=4)return false;++entries;}
        if (op==20 && a.size()==1) bool_type=a[0];
        if (!declarations && op==54) declarations=i;
        if (op==71 && a.size()>=2) {
            if (a[0]>=words[3]) return false;
            if (a.size()==3 && a[1]==1 && a[2]==0) {if(spec)return false;spec=a[0];}
            if (a.size()==3 && a[1]==34)m.sets[a[0]]=a[2];
            if (a.size()==3 && a[1]==33)m.bindings[a[0]]=a[2];
        }
        U result=0;
        if ((op>=19 && op<=39) && !a.empty())result=a[0];
        if ((op==43 || op==50 || op==59 || op==61 || op==65 || op==124 || op==128 || op==245) && a.size()>=2)result=a[1];
        if(result){if(result>=words[3] || m.definitions[result].offset)return false;m.definitions[result].offset=static_cast<U>(i);}
        i+=n;
    }
    const auto sc=m.get(spec,50);
    if(entries!=1 || !bool_type || !declarations || sc.size()!=3 || !m.integer(sc[0],32))return false;
    const U type=sc[0];
    std::vector<std::size_t> masks;
    for(std::size_t i=declarations;i<words.size();i+=words[i]>>16){
        const U n=words[i]>>16,op=words[i]&65535;
        if(op!=199 || n!=5 || words[i+1]!=type || !m.packed_load(words[i+3]))continue;
        const auto c=m.get(words[i+4],43);
        if(c.size()==3 && c[0]==type && c[2] && !(c[2]&~kPostprocessFlags))masks.push_back(i);
    }
    if(masks.empty() || masks.size()>128)return false;
    const U zero=words[3],bit=zero+1,shift=zero+2,test=zero+3,enabled=zero+4,flags=zero+5;
    U next=zero+6;std::size_t index=0;
    std::vector<U> output;output.reserve(words.size()+32+masks.size()*6);
    output.insert(output.end(),words.begin(),words.begin()+5);
    for(std::size_t i=5;i<words.size();i+=words[i]>>16){
        if(i==declarations)output.insert(output.end(),{
            (4u<<16)|43,type,zero,0,(4u<<16)|43,type,bit,kPostprocessEnable,
            (4u<<16)|43,type,shift,16,
            (6u<<16)|52,type,test,199,spec,bit,
            (6u<<16)|52,bool_type,enabled,171,test,zero,
            (6u<<16)|52,type,flags,194,spec,shift});
        if(index<masks.size() && masks[index]==i){
            const U selected=next++;
            output.insert(output.end(),{(6u<<16)|169,type,selected,enabled,flags,words[i+3]});
            output.insert(output.end(),words.begin()+i,words.begin()+i+(words[i]>>16));
            output[output.size()-2]=selected;++index;
        }else output.insert(output.end(),words.begin()+i,words.begin()+i+(words[i]>>16));
    }
    output[3]=next;bytes.resize(output.size()*4);std::memcpy(bytes.data(),output.data(),bytes.size());
    ++post_modules;post_sites.fetch_add(masks.size());return true;
}
bool PreparePostprocessShader(std::vector<std::uint8_t>& bytes,bool pixel,std::uint64_t hash,bool enabled){
    if(!pixel || !enabled || hash!=kPostprocessShader)return false;
    return SpecializePostprocess(bytes);
}
void NotePostprocessSelection(U spec){if(spec&kPostprocessEnable){++post_selections;post_last_flags.store((spec>>16)&kPostprocessFlags);}}
PostprocessCounters PostprocessStatistics(){return {post_modules.load(),post_sites.load(),post_selections.load(),post_last_flags.load()};}
}
