// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
namespace eot::nx {
struct ProfileWindow {
    bool started=false,done=false;
    std::uint64_t start=0;
    bool Update(bool requested,bool sceneReady,std::uint64_t now,std::uint64_t frequency) {
        if(done || !requested || !frequency) return false;
        if(!started) {
            if(!sceneReady) return false;
            started=true; start=now;
        }
        if((now-start)/frequency>=30) {done=true;return false;}
        return true;
    }
};
}
