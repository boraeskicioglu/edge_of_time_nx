# Own the native renderer worker on Horizon; newlib/libnx cannot detach it.
set(_eot_thread "${_eot_native_src}/gpu/render_thread.cpp")
file(READ "${_eot_thread}" _thread_text)
string(REPLACE "\r\n" "\n" _thread_text "${_thread_text}")
string(SHA256 _thread_sha "${_thread_text}")
if(NOT _thread_sha STREQUAL "28f0ece57305f7641ebf6c5d60de672383b351907a3ae488a60c98461991e1b6")
    message(FATAL_ERROR "Review changed renderer thread code before applying the Horizon ownership adapter")
endif()
set(_thread_before [=[
  std::mutex produce_mutex;
]=])
set(_thread_after [=[
  std::thread worker;  // libnx has no detach: keep ownership until join.
  std::mutex produce_mutex;
]=])
string(FIND "${_thread_text}" "${_thread_before}" _thread_match)
if(_thread_match LESS 0)
    message(FATAL_ERROR "Reviewed native thread edit no longer matches")
endif()
string(REPLACE "${_thread_before}" "${_thread_after}" _thread_text "${_thread_text}")
set(_thread_before [=[
  std::thread(WorkerMain).detach();
]=])
set(_thread_after [=[
  if (q.worker.joinable())
    q.worker.join();
  try {
    q.worker = std::thread(WorkerMain);
  } catch (...) {
    q.active.store(false, std::memory_order_release);
    q.stop.store(true, std::memory_order_release);
    throw;
  }
]=])
string(FIND "${_thread_text}" "${_thread_before}" _thread_match)
if(_thread_match LESS 0)
    message(FATAL_ERROR "Reviewed native thread edit no longer matches")
endif()
string(REPLACE "${_thread_before}" "${_thread_after}" _thread_text "${_thread_text}")
set(_thread_before [=[
  q.stop.store(true, std::memory_order_release);
  std::lock_guard lock(q.cv_mutex);
  q.cv_work.notify_all();
  q.cv_space.notify_all();
  q.cv_done.notify_all();
}
]=])
set(_thread_after [=[
  q.stop.store(true, std::memory_order_release);
  {
    std::lock_guard lock(q.cv_mutex);
    q.cv_work.notify_all();
    q.cv_space.notify_all();
    q.cv_done.notify_all();
  }
  // WorkerMain also takes cv_mutex on exit. Release it before joining.
  if (q.worker.joinable()) {
    q.worker.join();
    EOT_INFO("[gpu] render thread stopped and joined (Horizon)");
  }
}
]=])
string(FIND "${_thread_text}" "${_thread_before}" _thread_match)
if(_thread_match LESS 0)
    message(FATAL_ERROR "Reviewed native thread edit no longer matches")
endif()
string(REPLACE "${_thread_before}" "${_thread_after}" _thread_text "${_thread_text}")
set(_thread_adapted "${CMAKE_CURRENT_BINARY_DIR}/native-switch/render_thread.cpp")
set(_thread_changed TRUE)
if(EXISTS "${_thread_adapted}")
    file(READ "${_thread_adapted}" _thread_previous)
    if(_thread_previous STREQUAL _thread_text)
        set(_thread_changed FALSE)
    endif()
endif()
if(_thread_changed)
    file(WRITE "${_thread_adapted}" "${_thread_text}")
endif()
list(REMOVE_ITEM _eot_native_sources "${_eot_thread}")
list(APPEND _eot_native_sources "${_thread_adapted}")
