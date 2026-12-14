// SPDX-License-Identifier: GPL-3.0-or-later
#include "constant_file.h"
#include <array>
#include <cstdio>
#include <cstdlib>
#include <windows.h>
int main(){
    auto check=[](bool ok){if(!ok)std::abort();};
    SYSTEM_INFO info{};GetSystemInfo(&info);const size_t page=info.dwPageSize;
    check(page>=4096);
    auto* memory=static_cast<unsigned char*>(VirtualAlloc(nullptr,page*3,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE));check(memory);
    DWORD old=0;check(VirtualProtect(memory+page*2,page,PAGE_NOACCESS,&old));
    std::array<unsigned char,8192> output;
    for(const size_t bytes:{size_t(1),size_t(256),size_t(3584),size_t(4096),size_t(8191),size_t(8192)}){
        auto* source=memory+page*2-bytes;
        for(size_t i=0;i<bytes;++i)source[i]=static_cast<unsigned char>((i*37+13)&255);
        check(eot::nx::deko::PadFloatFile(output.data(),output.size(),source,bytes));
        for(size_t i=0;i<output.size();++i)check(output[i]==(i<bytes?source[i]:0));
    }
    output.fill(0xa5);
    check(!eot::nx::deko::PadFloatFile(output.data(),output.size(),memory+page*2,8193));
    for(auto byte:output)check(byte==0xa5);
    check(!eot::nx::deko::PadFloatFile(output.data(),8191,memory,1));
    check(!eot::nx::deko::PadFloatFile(output.data(),8192,memory,0));
    VirtualFree(memory,0,MEM_RELEASE);
    std::puts("PASS: six guarded input sizes, exact current+previous bytes, zero padding, invalid input leaves output unchanged");
}
