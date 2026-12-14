// SPDX-License-Identifier: GPL-3.0-or-later
// PsoRecords queues incremental CSV rows, not full snapshots. Never coalesce
// batches by path or truncate the previous session's observed records.
#pragma once
#include <condition_variable>
#include <deque>
#include <filesystem>
#include <fstream>
#include <functional>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
namespace eot::nx::deko {
class PsoRecordWriter {
public:
    explicit PsoRecordWriter(std::function<void(const std::string&)> error)
        :error_(std::move(error)),worker_([this]{Run();}){}
    ~PsoRecordWriter(){Stop();}
    bool Queue(const std::string& path,const std::string& header,std::vector<std::string>& rows){
        if(rows.empty())return true;
        size_t bytes=header.size();for(const auto& row:rows)bytes+=row.size()+1;
        std::lock_guard lock(mutex_);
        if(stop_||bytes>8*1024*1024||queued_+bytes>16*1024*1024)return false;
        jobs_.push_back({path,header,{},bytes});jobs_.back().rows.swap(rows);queued_+=bytes;
        wake_.notify_one();return true;
    }
    void Stop(){
        {std::lock_guard lock(mutex_);stop_=true;}wake_.notify_one();
        if(worker_.joinable())worker_.join();
    }
private:
    struct Job{std::string path,header;std::vector<std::string> rows;size_t bytes;};
    void Run(){for(;;){
        Job job;
        {std::unique_lock lock(mutex_);wake_.wait(lock,[this]{return stop_||!jobs_.empty();});
         if(jobs_.empty()&&stop_)return;
         job=std::move(jobs_.front());jobs_.pop_front();queued_-=job.bytes;}
        std::error_code ec;
        const bool exists=std::filesystem::exists(job.path,ec);
        bool empty=!exists;
        if(!ec&&exists)empty=std::filesystem::file_size(job.path,ec)==0;
        if(ec){error_("cannot inspect observed cache: "+job.path);continue;}
        std::ofstream out(job.path,std::ios::binary|std::ios::app);
        if(empty){out<<job.header;if(!job.header.empty()&&job.header.back()!='\n')out<<'\n';}
        for(const auto& row:job.rows){out<<row;if(row.empty()||row.back()!='\n')out<<'\n';}
        out.close();if(!out)error_("cannot append observed cache: "+job.path);
    }}
    std::function<void(const std::string&)> error_;
    std::mutex mutex_;std::condition_variable wake_;std::deque<Job> jobs_;
    bool stop_=false;size_t queued_=0;std::thread worker_;
};
}
