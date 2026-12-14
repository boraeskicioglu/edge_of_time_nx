// Compare original and lifted mono (sub_822DE7A0) + stereo (sub_822E0598) DSP
// kernels with identical guest buffers, including in-place aliasing & both modes.
#define NOMINMAX
#include <windows.h>
#include <rex/ppc/context.h>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <vector>
#include "guest-memory-macros.inc"
#define DEFINE_REX_FUNC(name) void name(PPCContext& ctx,uint8_t* base)
#define REX_FUNC_PROLOGUE() ((void)0)

static int g_fast_calls[2] = {0, 0};
static int g_fallback_calls[2] = {0, 0};
static int g_inplace_out4[2] = {0, 0};

static void __savegprlr_14(PPCContext&,uint8_t*) {}
static void __savefpr_26(PPCContext&,uint8_t*) {}
static void __savefpr_21(PPCContext&,uint8_t*) {}
static void __restgprlr_14(PPCContext&,uint8_t*) {}
static void __restfpr_26(PPCContext&,uint8_t*) {}
static void __restfpr_21(PPCContext&,uint8_t*) {}
static void sub_822DB8F8(PPCContext&,uint8_t*) {}
static void sub_822DB320(PPCContext&,uint8_t*) {}
static void sub_822DBC80(PPCContext&,uint8_t*) {}
static void sub_822DB588(PPCContext&,uint8_t*) {}

#define sub_822DE7A0 dsp_mono_original
#include "dsp_original.inc"
#undef sub_822DE7A0
#include "dsp_local.inc"

#define sub_822E0598 dsp_stereo_original
#include "dsp_stereo_original.inc"
#undef sub_822E0598
#include "dsp_stereo_local.inc"

extern "C" void EotDspNoteCall(int kind, int fast, int in_place_out4, int /*in_place_in6*/) {
    if (kind >= 0 && kind < 2) {
        if (fast) ++g_fast_calls[kind];
        else ++g_fallback_calls[kind];
        if (fast && in_place_out4) ++g_inplace_out4[kind];
    }
}

int main() {
    constexpr uint32_t state = 0x10000;
    constexpr uint32_t input6 = 0x90000;
    constexpr uint32_t input5 = 0x94000;
    constexpr uint32_t output4 = 0x98000;
    constexpr uint32_t stack = 0xA0000;
    constexpr uint32_t range = 0xA0000;
    auto* base = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_NOACCESS));
    if (!base || !VirtualAlloc(base + state, range, MEM_COMMIT, PAGE_READWRITE) ||
        !VirtualAlloc(base + 0x82000000, 0x100000, MEM_COMMIT, PAGE_READWRITE)) return 2;
    std::vector<uint8_t> fixture(range), expected(range);
    std::mt19937 rand(0x822DE7A0);

    const uint32_t idx_offs[] = {
        67680u,67696u,67700u,67704u,68256u,68260u,76480u,76496u,76500u,76504u,
        77568u,77572u,79648u,79652u,83776u,83780u,83784u,85856u,85860u,87936u,87940u,
        104432u,104436u,104440u,106544u,106548u,108624u,108628u,125120u,125124u,125128u,
        133376u,133380u,141600u,141604u,149824u,149828u,153952u,153956u,
        170368u,170372u,170376u,178624u,178628u,186848u,186852u,195072u,195076u,199200u,199204u,
        215616u,215620u,215624u,217728u,217732u,219808u,219812u,
        351016u,351020u,353072u,353088u,353092u,353096u,353648u,353652u,
        361872u,361888u,361892u,361896u,362960u,362964u,365040u,365044u,
        369168u,369172u,369176u,371248u,371252u,373328u,373332u
    };
    const uint32_t shift_offs[] = {
        87976u,87996u,88024u,104472u,108664u,108684u,108712u,125160u,170408u,215656u
    };
    const uint32_t stress_counts[] = {0,1,2,3,7,17,64,256,512};

    auto run_suite = [&](const char* label, void(*orig_fn)(PPCContext&,uint8_t*), void(*fast_fn)(PPCContext&,uint8_t*), uint32_t state_end) -> bool {
        // 200 zero-state cases
        for (unsigned trial = 0; trial < 200; ++trial) {
            std::memset(base + state, 0, range);
            for (unsigned i = 0; i < 2048; ++i) {
                const auto bits = std::bit_cast<uint32_t>(float(int(rand() % 2000) - 1000) / 1024.0f);
                REX_STORE_U32(input6 + 4 * i, bits);
            }
            for (auto addr : {0x82001488u,0x8200148cu,0x8200f9e8u,0x82000810u,0x82000814u,0x82068EECu})
                REX_STORE_U32(addr, std::bit_cast<uint32_t>(0.25f));
            PPCContext ctx{};
            ctx.r1.u32 = stack; ctx.r3.u32 = state;
            ctx.r4.u32 = (trial % 4 == 0) ? input6 : output4;
            ctx.r5.u32 = input6;
            ctx.r6.u32 = input6;
            ctx.r7.u32 = trial == 0 ? 0 : (trial % 3 == 0 ? 512 : 1 + trial);
            ctx.f1.f64 = trial % 2 ? 0.75 : 0.25;
            ctx.fpscr.InitHost();
            if (trial % 2) ctx.fpscr.enableFlushMode();
            const auto saved_fpscr = ctx.fpscr;
            PPCContext ref = ctx;
            std::memcpy(fixture.data(), base + state, range);
            orig_fn(ref, base);
            std::memcpy(expected.data(), base + state, range);
            std::memcpy(base + state, fixture.data(), range);
            ctx.fpscr = saved_fpscr;
            if (trial % 2) ctx.fpscr.enableFlushMode();
            fast_fn(ctx, base);
            if (std::memcmp(expected.data(), base + state, range) != 0 ||
                std::memcmp(&ref, &ctx, sizeof(ctx)) != 0) {
                std::fprintf(stderr, "%s zero-state diff in case %u\n", label, trial);
                return false;
            }
        }
        // 100 non-zero random-state cases covering both modes, out4==in5, in5==in6, all-same, disjoint, 64-bit f1
        for (unsigned trial = 0; trial < 100; ++trial) {
            std::memset(base + state, 0, range);
            for (uint32_t off = 65536; off < state_end; off += 4) {
                const float f = float(int(rand() % 2000) - 1000) / 4096.0f;
                REX_STORE_U32(state + off, std::bit_cast<uint32_t>(f));
            }
            REX_STORE_U32(state + 219848, (trial % 3 == 0) ? 1u : 0u);
            for (uint32_t off : idx_offs)
                if (off < state_end) REX_STORE_U32(state + off, rand() & 0x3Fu);
            for (uint32_t off : shift_offs)
                REX_STORE_U32(state + off, rand() & 1u);
            for (unsigned i = 0; i < 2048; ++i) {
                REX_STORE_U32(input6 + 4*i, std::bit_cast<uint32_t>(float(int(rand()%2000)-1000)/1024.0f));
                REX_STORE_U32(input5 + 4*i, std::bit_cast<uint32_t>(float(int(rand()%2000)-1000)/1024.0f));
                REX_STORE_U32(output4 + 4*i, std::bit_cast<uint32_t>(float(int(rand()%2000)-1000)/1024.0f));
            }
            for (auto addr : {0x82001488u,0x8200148cu,0x8200f9e8u,0x82000810u,0x82000814u,0x82068EECu})
                REX_STORE_U32(addr, std::bit_cast<uint32_t>(0.375f));
            REX_STORE_U32(state + 219840, std::bit_cast<uint32_t>(0.125f));
            PPCContext ctx{};
            ctx.r1.u32 = stack; ctx.r3.u32 = state;
            // Cycle all 4 aliasing patterns: disjoint, in5==in6, out4==in5, all-same!
            switch (trial % 4) {
                case 0: ctx.r4.u32 = output4; ctx.r5.u32 = input5; ctx.r6.u32 = input6; break;
                case 1: ctx.r4.u32 = output4; ctx.r5.u32 = input6; ctx.r6.u32 = input6; break;
                case 2: ctx.r4.u32 = input5;  ctx.r5.u32 = input5; ctx.r6.u32 = input6; break;
                default: ctx.r4.u32 = input6; ctx.r5.u32 = input6; ctx.r6.u32 = input6; break;
            }
            ctx.r7.u32 = stress_counts[trial % 9];
            ctx.f1.f64 = (trial % 4 == 0) ? 0.12345678901234567 : ((trial % 2) ? 0.001953125 : 0.00314159265358979);
            ctx.fpscr.InitHost();
            if (trial % 2) ctx.fpscr.enableFlushMode();
            const auto saved_fpscr = ctx.fpscr;
            PPCContext ref = ctx;
            std::memcpy(fixture.data(), base + state, range);
            orig_fn(ref, base);
            std::memcpy(expected.data(), base + state, range);
            std::memcpy(base + state, fixture.data(), range);
            ctx.fpscr = saved_fpscr;
            if (trial % 2) ctx.fpscr.enableFlushMode();
            fast_fn(ctx, base);
            if (std::memcmp(expected.data(), base + state, range) != 0 ||
                std::memcmp(&ref, &ctx, sizeof(ctx)) != 0) {
                std::fprintf(stderr, "%s non-zero stress diff in case %u (alias=%u N=%u)\n",
                             label, trial, trial % 4, stress_counts[trial % 9]);
                return false;
            }
        }
        return true;
    };

    if (!run_suite("mono(sub_822DE7A0)", dsp_mono_original, sub_822DE7A0, 224000)) return 3;
    if (!run_suite("stereo(sub_822E0598)", dsp_stereo_original, sub_822E0598, 380000)) return 4;
    if (g_fast_calls[0] < 250 || g_fast_calls[1] < 250 || g_inplace_out4[0] < 50 || g_inplace_out4[1] < 50 || g_fallback_calls[0] != 0 || g_fallback_calls[1] != 0) {
        std::fprintf(stderr, "Unexpected fast/fallback stats: mono=%d/%d(inp=%d) stereo=%d/%d(inp=%d)\n",
                     g_fast_calls[0], g_fallback_calls[0], g_inplace_out4[0],
                     g_fast_calls[1], g_fallback_calls[1], g_inplace_out4[1]);
        return 5;
    }
    VirtualFree(base, 0, MEM_RELEASE);
    std::printf("PASS: 600 bit-identical DSP cases (300 mono + 300 stereo, in-place+disjoint+both-mode; fast=%d/%d inplace=%d/%d)\n",
                g_fast_calls[0], g_fast_calls[1], g_inplace_out4[0], g_inplace_out4[1]);
    return 0;
}
