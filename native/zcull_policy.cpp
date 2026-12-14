// SPDX-License-Identifier: GPL-3.0-or-later
#include "zcull_policy.h"
#include <rex/cvar.h>
REXCVAR_DEFINE_BOOL(eot_switch_zcull, true, "EdgeOfTime/Switch",
                   "Hierarchical depth culling for the single-sample main scene")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
namespace eot::nx {
bool ZcullEnabled() { return REXCVAR_GET(eot_switch_zcull); }
}
