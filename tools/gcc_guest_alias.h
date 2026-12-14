// From the BSD-3-Clause ReXGlue Switch fork's pch_h.inja.
#pragma once
#if defined(__GNUC__) && !defined(__clang__)
#define DEFINE_REX_FUNC(name) \
  extern "C" REX_FUNC(name) __attribute__((alias("__imp__" #name), weak, noinline)); \
  REX_EXTERN(__imp__##name)
#endif
