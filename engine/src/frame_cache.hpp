#pragma once
#include "compositor.hpp"
#include <cstddef>
#include <list>
#include <memory>
#include <string>
#include <unordered_map>

namespace anime {

class FrameCache {
public:
    explicit FrameCache(size_t capacity = 24) : capacity_(capacity) {}
    std::shared_ptr<const Frame> get(const std::string& key);
    void put(const std::string& key, std::shared_ptr<Frame> frame);
    void clear();
    size_t size() const { return entries_.size(); }

private:
    size_t capacity_;
    std::list<std::string> order_;
    std::unordered_map<std::string,
        std::pair<std::shared_ptr<Frame>, std::list<std::string>::iterator>> entries_;
    void touch(const std::string& key);
};

}  // namespace anime
