// SPDX-License-Identifier: GPL-3.0-or-later
// Disc 0.0.0.2 GPU progress poll, verified from the actual Switch stack trace.
// Keep the original poll's progress, timeout, recovery and register behavior.
#include "eot_disc_audit_pch.h"
#include <rex/cvar.h>
#include <rex/hook.h>
#include <chrono>
#include <thread>

REXCVAR_DEFINE_BOOL(eot_gpu_poll_yield, true, "EOT CPU",
                    "Sleep briefly when the disc GPU read pointer has not advanced")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_INT32(eot_gpu_poll_sleep_us, 200, "EOT CPU",
                     "Sleep per unchanged GPU progress poll, in microseconds")
    .range(100, 2000)
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);

REX_EXTERN(__imp__sub_82231CF0);

namespace {
using Clock = std::chrono::steady_clock;
struct PollStats {
  uint64_t polls = 0, sleeps = 0, slept_ns = 0, longest_ns = 0;
  uint32_t until_report_check = 2048;
  Clock::time_point report_start = Clock::now();
  void Record(bool slept, uint64_t ns) {
    ++polls;
    if (slept) {
      ++sleeps;
      slept_ns += ns;
      if (ns > longest_ns) longest_ns = ns;
    }
    if (--until_report_check != 0) return;
    until_report_check = 2048;
    const auto now = Clock::now();
    if (now - report_start < std::chrono::seconds(10)) return;
    const double seconds = std::chrono::duration<double>(now - report_start).count();
    REXLOG_INFO("[eot_gpu_wait] {:.1f} s: {} original polls, {} unchanged-pointer sleeps; {:.1f} ms asleep, worst {:.3f} ms",
                seconds, polls, sleeps, double(slept_ns) / 1e6, double(longest_ns) / 1e6);
    polls = sleeps = slept_ns = longest_ns = 0;
    report_start = now;
  }
};
}  // namespace

REX_HOOK_RAW(sub_82231CF0) {
  if (!REXCVAR_GET(eot_gpu_poll_yield)) {
    __imp__sub_82231CF0(ctx, base);
    return;
  }

  // These are EOT disc offsets, not SA2/NFSMW offsets. Use the generated
  // accessors, including the PC physical-address offset and big-endian loads.
  const uint32_t state = ctx.r3.u32;
  const uint32_t device = REX_LOAD_U32(state);
  const bool recovering = (REX_LOAD_U8(device + 11069) & 0x02) != 0;
  bool slept = false;
  uint64_t slept_ns = 0;
  if (!recovering) {
    const uint32_t read_pointer_address = REX_LOAD_U32(device + 11024);
    const uint32_t seen = REX_LOAD_U32(state + 8);
    if (REX_LOAD_U32(read_pointer_address) == seen) {
      const auto before = Clock::now();
      // Bounded sleep needs no new notification handshake and cannot lose
      // a wake-up. The original poll rechecks progress immediately afterwards.
      std::this_thread::sleep_for(std::chrono::microseconds(REXCVAR_GET(eot_gpu_poll_sleep_us)));
      slept_ns = std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - before).count();
      slept = true;
    }
  }

  __imp__sub_82231CF0(ctx, base);
  thread_local PollStats stats;
  stats.Record(slept, slept_ns);
}
