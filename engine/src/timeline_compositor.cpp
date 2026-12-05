#include "timeline_compositor.hpp"
#include <algorithm>

namespace anime {

Frame compose_timeline(const Timeline& timeline, double time,
                       int width, int height,
                       const std::map<std::string, Frame>& frames,
                       RGBA background) {
    Frame canvas = solid_frame(width, height, background);
    for (const auto& clip : timeline.clips()) {
        if (clip.role == "audio" || clip.role == "caption") continue;
        if (time < clip.start || time >= clip.end()) continue;
        auto it = frames.find(clip.id);
        if (it == frames.end() || it->second.empty()) continue;
        blend(canvas, it->second, 0, 0, 1.0f);
    }
    return canvas;
}

}  // namespace anime
