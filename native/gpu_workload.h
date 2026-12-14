// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <array>
#include <cstdint>
namespace eot::nx {
struct MainDrawRow {
    std::uint64_t vs=0, ps=0, draws=0, elements=0, vertexUniform=0, pixelUniform=0;
    bool additive=false;
};
// Render-worker owned. Fixed capacity, no allocations, clocks or GPU queries.
struct MainDrawCensus {
    static constexpr std::uint32_t capacity=256;
    std::array<MainDrawRow,capacity> rows{};
    std::uint64_t total=0, overflow=0;
    void Add(std::uint64_t vs, std::uint64_t ps, std::uint32_t elements,
             bool additive, bool vertexUniform, bool pixelUniform) {
        ++total;
        std::uint64_t key=vs^(ps+(ps<<17))^(additive?0x9e3779b97f4a7c15ull:0);
        key^=key>>33; key*=0xff51afd7ed558ccdull; key^=key>>33;
        for(std::uint32_t probe=0;probe<capacity;++probe) {
            auto& row=rows[(std::uint32_t(key)+probe)&(capacity-1)];
            if(row.draws && (row.vs!=vs || row.ps!=ps || row.additive!=additive)) continue;
            row.vs=vs; row.ps=ps; row.additive=additive;
            ++row.draws; row.elements+=elements;
            row.vertexUniform+=vertexUniform; row.pixelUniform+=pixelUniform;
            return;
        }
        ++overflow;
    }
    template<class Fn> void Top(std::uint32_t limit, Fn emit) const {
        std::array<bool,capacity> emitted{};
        for(std::uint32_t n=0;n<limit && n<capacity;++n) {
            std::uint32_t best=capacity;
            for(std::uint32_t i=0;i<capacity;++i)
                if(!emitted[i] && rows[i].draws &&
                   (best==capacity || rows[i].draws>rows[best].draws)) best=i;
            if(best==capacity) break;
            emitted[best]=true; emit(rows[best]);
        }
    }
    void Reset() { rows={}; total=overflow=0; }
};
void NoteMainSceneDraw(std::uint64_t vs,std::uint64_t ps,std::uint32_t elements,
                       bool additive,bool vertexUniform,bool pixelUniform);
void ReportMainSceneDraws();
}
