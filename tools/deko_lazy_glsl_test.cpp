// SPDX-License-Identifier: GPL-3.0-or-later
#include "lazy_glsl.h"
#include <atomic>
#include <cstdio>
#include <thread>
#include <vector>
using eot::nx::deko::LazyGlsl;
int main(){
    auto check=[](bool ok){if(!ok)std::abort();};
    LazyGlsl::ClearRecent();
    check(LazyGlsl::ResidentBytes()==0);
    std::atomic<unsigned> reads{0};
    auto source=std::make_unique<LazyGlsl>("original");
    source->SetLoader([&]{++reads;return std::string("original");});
    check(LazyGlsl::ResidentBytes()==0);
    auto held=source->Acquire();
    std::vector<std::thread> workers;
    for(unsigned i=0;i<8;++i)workers.emplace_back([&]{for(unsigned n=0;n<100;++n)check(*source->Acquire()=="original");});
    for(auto& worker:workers)worker.join();
    check(reads==1);
    LazyGlsl::ClearRecent();source.reset();
    check(*held=="original" && LazyGlsl::ResidentBytes()==8);
    held.reset();check(LazyGlsl::ResidentBytes()==0);
    std::vector<std::unique_ptr<LazyGlsl>> many;
    for(unsigned i=0;i<40;++i){
        auto s=std::make_unique<LazyGlsl>(std::string(1024*1024,'x'));
        s->SetLoader([]{return std::string(1024*1024,'x');});s->Acquire();many.push_back(std::move(s));
    }
    check(LazyGlsl::ResidentBytes()<=8*1024*1024);
    LazyGlsl::ClearRecent();check(LazyGlsl::ResidentBytes()==0);
    LazyGlsl failed("discard");failed.SetLoader([]{return std::string();});
    check(!failed.Acquire());
    std::puts("PASS: concurrent single-load, compiler-held lifetime, 8 MiB recent bound, failed reload, zero retained sources");
}
