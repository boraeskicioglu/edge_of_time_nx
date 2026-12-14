# Keep the pinned compiler unchanged; compile a checked copy with four workers.
set(_xenos_dir "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/XenosRecomp")
set(_xenos_main "${_xenos_dir}/main.cpp")
file(READ "${_xenos_main}" _xenos_text)
string(REPLACE "\r\n" "\n" _xenos_text "${_xenos_text}")
string(SHA256 _xenos_hash "${_xenos_text}")
if(NOT _xenos_hash STREQUAL "3182324ad24e478f0f3ea8fc5fa3f406c4c8818e7d8567909b012ce50661dbad")
    message(FATAL_ERROR "Review the changed EOT XenosRecomp compiler before applying the bounded worker adapter")
endif()
set(_parallel_original "    std::for_each(std::execution::par_unseq, container.begin(), container.end(), fn);")
string(FIND "${_xenos_text}" "${_parallel_original}" _parallel_pos)
if(_parallel_pos LESS 0)
    message(FATAL_ERROR "EOT shader compiler parallel loop no longer matches")
endif()
set(_parallel_bounded [=[
    using Iterator = typename Container::iterator;
    std::vector<Iterator> items;
    items.reserve(container.size());
    for (auto it = container.begin(); it != container.end(); ++it)
        items.push_back(it);
    std::atomic<size_t> next{0};
    std::atomic<size_t> done{0};
    std::vector<std::thread> workers;
    const size_t count = std::min<size_t>(4, items.size());
    for (size_t w = 0; w < count; ++w)
        workers.emplace_back([&] {
            for (size_t i; (i = next.fetch_add(1)) < items.size();) {
                fn(*items[i]);
                const size_t completed = done.fetch_add(1) + 1;
                if (completed % 256 == 0 || completed == items.size()) {
                    if (const char* path = std::getenv("EOT_SHADER_PROGRESS")) {
                        static std::mutex progress_mutex;
                        std::lock_guard lock(progress_mutex);
                        if (FILE* file = std::fopen(path, "a")) {
                            std::fprintf(file, "%zu/%zu shader jobs\n", completed, items.size());
                            std::fclose(file);
                        }
                    }
                }
            }
        });
    for (auto& worker : workers)
        worker.join();
]=])
string(REPLACE "${_parallel_original}" "${_parallel_bounded}" _xenos_text "${_xenos_text}")
set(_bounded_main "${CMAKE_CURRENT_BINARY_DIR}/eot-shader-compiler/main.cpp")
file(MAKE_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/eot-shader-compiler")
set(_write_bounded TRUE)
if(EXISTS "${_bounded_main}")
    file(READ "${_bounded_main}" _bounded_current)
    if(_bounded_current STREQUAL _xenos_text)
        set(_write_bounded FALSE)
    endif()
endif()
if(_write_bounded)
    file(WRITE "${_bounded_main}" "${_xenos_text}")
endif()
set_source_files_properties("${_xenos_main}"
    DIRECTORY "${_xenos_dir}" PROPERTIES HEADER_FILE_ONLY TRUE)
target_sources(XenosRecomp PRIVATE "${_bounded_main}")
target_include_directories(XenosRecomp PRIVATE "${_xenos_dir}")
