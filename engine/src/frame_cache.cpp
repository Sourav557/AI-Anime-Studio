#include "frame_cache.hpp"

namespace anime {

void FrameCache::touch(const std::string& key) {
    auto it = entries_.find(key);
    if (it == entries_.end()) return;
    order_.erase(it->second.second);
    order_.push_front(key);
    it->second.second = order_.begin();
}

std::shared_ptr<const Frame> FrameCache::get(const std::string& key) {
    auto it = entries_.find(key);
    if (it == entries_.end()) return nullptr;
    touch(key);
    return it->second.first;
}

void FrameCache::put(const std::string& key, std::shared_ptr<Frame> frame) {
    if (!frame || capacity_ == 0) return;
    auto it = entries_.find(key);
    if (it != entries_.end()) {
        it->second.first = std::move(frame);
        touch(key);
        return;
    }
    order_.push_front(key);
    entries_[key] = {std::move(frame), order_.begin()};
    while (entries_.size() > capacity_) {
        const std::string victim = order_.back();
        order_.pop_back();
        entries_.erase(victim);
    }
}

void FrameCache::clear() {
    entries_.clear();
    order_.clear();
}

}  // namespace anime
