#include "timeline.hpp"
#include <algorithm>
#include <stdexcept>

namespace anime {

Timeline::Timeline(std::vector<Clip> clips, double fps)
    : clips_(std::move(clips)), fps_(fps) {
    sort();
}

void Timeline::sort() {
    std::sort(clips_.begin(), clips_.end(), [](const Clip& a, const Clip& b) {
        if (a.track != b.track) return a.track < b.track;
        if (a.start != b.start) return a.start < b.start;
        return a.id < b.id;
    });
}

double Timeline::duration() const {
    double value = 0.0;
    for (const auto& clip : clips_) value = std::max(value, clip.end());
    return value;
}

std::optional<Clip> Timeline::find(const std::string& id) const {
    for (const auto& clip : clips_) if (clip.id == id) return clip;
    return std::nullopt;
}

std::vector<Clip> Timeline::range(double start, double end) const {
    std::vector<Clip> result;
    for (const auto& clip : clips_) {
        if (clip.start < end && clip.end() > start) result.push_back(clip);
    }
    return result;
}

bool Timeline::replace(const Clip& clip) {
    for (auto& item : clips_) {
        if (item.id == clip.id) { item = clip; sort(); return true; }
    }
    return false;
}

Timeline trim_clip(const Timeline& timeline, const std::string& id,
                   double in_point, double duration) {
    auto clip = timeline.find(id);
    if (!clip) throw std::out_of_range("unknown clip: " + id);
    if (duration <= 0) throw std::invalid_argument("duration must be positive");
    Timeline result(timeline.clips(), timeline.fps());
    Clip updated = *clip;
    updated.in_point = std::max(0.0, in_point);
    updated.duration = duration;
    result.replace(updated);
    return result;
}

Timeline move_clip(const Timeline& timeline, const std::string& id,
                   int track, double start) {
    auto clip = timeline.find(id);
    if (!clip) throw std::out_of_range("unknown clip: " + id);
    if (track < 0) throw std::invalid_argument("track must be >= 0");
    Timeline result(timeline.clips(), timeline.fps());
    Clip updated = *clip;
    updated.track = track;
    updated.start = std::max(0.0, start);
    result.replace(updated);
    return result;
}

Timeline split_clip(const Timeline& timeline, const std::string& id,
                    double at) {
    auto clip = timeline.find(id);
    if (!clip) throw std::out_of_range("unknown clip: " + id);
    if (!(clip->start < at && at < clip->end()))
        throw std::invalid_argument("split point must be inside the clip");
    std::vector<Clip> output;
    for (const auto& item : timeline.clips()) {
        if (item.id != id) { output.push_back(item); continue; }
        Clip left = item;
        left.duration = at - item.start;
        Clip right = item;
        right.id = item.id + "_b";
        right.start = at;
        right.in_point = item.in_point + (at - item.start);
        right.duration = item.end() - at;
        output.push_back(left);
        output.push_back(right);
    }
    return Timeline(output, timeline.fps());
}

}  // namespace anime
