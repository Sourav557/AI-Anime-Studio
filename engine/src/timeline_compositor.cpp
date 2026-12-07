#include "timeline_compositor.hpp"
#include "text_renderer.hpp"
#include <algorithm>

namespace anime {

Frame compose_timeline(const Timeline& timeline, double time,
                       int width, int height,
                       const std::map<std::string, Frame>& frames,
                       RGBA background, const std::string& font_path) {
    Frame canvas = solid_frame(width, height, background);
    std::vector<const Clip*> active;
    for (const auto& clip : timeline.clips()) {
        if (time >= clip.start && time < clip.end()) active.push_back(&clip);
    }
    std::stable_sort(active.begin(), active.end(),
                     [](const Clip* a, const Clip* b) {
                         return a->track < b->track;
                     });
    for (const Clip* item : active) {
        const Clip& clip = *item;
        if (time < clip.start || time >= clip.end()) continue;
        if (clip.role == "caption") {
            if (!font_path.empty() && !clip.text.empty()) {
                const float size = std::max(14.0f, height * 0.045f);
                render_text_block(
                    canvas, clip.text, static_cast<int>(width * 0.06f),
                    static_cast<int>(height * 0.80f),
                    static_cast<int>(width * 0.88f), size, size * 0.25f,
                    {255, 255, 255, 255}, {0, 0, 0, 255}, font_path);
            }
            continue;
        }
        if (clip.role == "audio") continue;
        auto it = frames.find(clip.id);
        if (it == frames.end() || it->second.empty()) continue;
        blend(canvas, it->second, clip.x, clip.y, clip.opacity);
    }
    return canvas;
}

}  // namespace anime
