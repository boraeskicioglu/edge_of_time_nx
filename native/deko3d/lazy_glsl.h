// SPDX-License-Identifier: GPL-3.0-or-later
// Source ownership follows renut-nx's MIT Deko3DGlslSource (2026-11-01).
// EOT additionally bounds the recent cache by bytes as well as entry count.
#pragma once
#include <atomic>
#include <cstdint>
#include <deque>
#include <functional>
#include <memory>
#include <mutex>
#include <string>

namespace eot::nx::deko {
class LazyGlsl {
public:
    using Text = std::shared_ptr<const std::string>;
    explicit LazyGlsl(std::string source) : kept_(Counted(std::move(source))) {}
    void SetLoader(std::function<std::string()> loader) {
        if (!loader) return;
        std::lock_guard lock(mutex_);
        if(kept_) weak_=kept_;
        kept_.reset();
        loader_=std::move(loader);
    }
    Text Acquire() {
        Text text;
        {
            std::lock_guard lock(mutex_);
            if (kept_) return kept_;
            text=weak_.lock();
            if (!text && loader_) {
                std::string source=loader_();
                if (!source.empty()) {text=Counted(std::move(source));weak_=text;}
            }
        }
        if (text) {
            auto& recent=Recent();
            std::lock_guard lock(recent.mutex);
            // No repeated strong references to the same live text.
            for (auto it=recent.texts.begin();it!=recent.texts.end();++it) {
                if (it->get()==text.get()) {
                    recent.bytes-=(*it)->size();recent.texts.erase(it);break;
                }
            }
            if (text->size()<=MaxRecentBytes) {
                recent.bytes+=text->size();recent.texts.push_back(text);
            }
            while (recent.texts.size()>32 || recent.bytes>MaxRecentBytes) {
                recent.bytes-=recent.texts.front()->size();recent.texts.pop_front();
            }
        }
        return text;
    }
    static void ClearRecent() {
        auto& recent=Recent();std::lock_guard lock(recent.mutex);
        recent.texts.clear();recent.bytes=0;
    }
    static uint64_t ResidentBytes() {return Bytes().load(std::memory_order_relaxed);}
private:
    static constexpr size_t MaxRecentBytes=8*1024*1024;
    struct RecentTexts {std::mutex mutex;std::deque<Text> texts;size_t bytes=0;};
    static RecentTexts& Recent() {static RecentTexts value;return value;}
    static std::atomic<uint64_t>& Bytes() {static std::atomic<uint64_t> value{0};return value;}
    static Text Counted(std::string source) {
        const size_t size=source.size();
        auto* text=new std::string(std::move(source));
        Bytes().fetch_add(size,std::memory_order_relaxed);
        return Text(text,[size](const std::string* value){Bytes().fetch_sub(size,std::memory_order_relaxed);delete value;});
    }
    std::mutex mutex_;
    Text kept_;
    std::weak_ptr<const std::string> weak_;
    std::function<std::string()> loader_;
};
}
