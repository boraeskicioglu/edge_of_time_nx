// SPDX-License-Identifier: GPL-3.0-or-later
#include "pso_record_writer.h"
#include <atomic>
#include <chrono>
#include <cstdio>
int main(){
    auto check=[](bool ok){if(!ok)std::abort();};
    const auto folder=std::filesystem::path("out/deko-archive-tools")/std::to_string(std::chrono::steady_clock::now().time_since_epoch().count());
    std::filesystem::create_directory(folder);const auto path=folder/"rows.csv";
    {std::ofstream out(path);out<<"hash,value\nold,0\n";}
    std::atomic<unsigned> errors{0};
    {
        eot::nx::deko::PsoRecordWriter writer([&](const auto&){++errors;});
        for(unsigned n=0;n<100;++n){std::vector<std::string> rows{std::to_string(n)+",1"};check(writer.Queue(path.string(),"hash,value",rows));check(rows.empty());}
        writer.Stop();std::vector<std::string> late{"late,1"};check(!writer.Queue(path.string(),"hash,value",late));check(!late.empty());
    }
    std::ifstream in(path);std::string line;unsigned count=0,headers=0;bool old=false;
    while(std::getline(in,line)){++count;headers+=line=="hash,value";old|=line=="old,0";}
    in.close();check(errors==0&&count==102&&headers==1&&old);
    std::filesystem::remove(path);std::filesystem::remove(folder);
    std::puts("PASS: 100 incremental batches appended, existing rows retained, one header, shutdown drains jobs, late queue rejected");
}
