// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cerrno>
#include <string>
namespace eot::nx {
struct CachePublishResult {bool okay;const char* stage;int error;int restore_error=0;};
// Horizon's file rename doesn't replace an existing destination. Keep a
// previous valid cache at .bak through every publication/crash boundary.
template<class Ops>
CachePublishResult PublishCache(const std::string& temporary,const std::string& path,Ops& ops) {
 const auto backup=path+".bak";int error=0;const bool exists=ops.exists(path,error);
 if(error)return {false,"stat",error};
 if(exists) {
  error=ops.remove(backup);if(error && error!=ENOENT)return {false,"remove-backup",error};
  error=ops.rename(path,backup);if(error)return {false,"backup",error};
 }
 error=ops.rename(temporary,path);
 if(error){const int restore=exists?ops.rename(backup,path):0;return {false,"publish",error,restore};}
 return {true,"complete",0};
}
}
