#pragma once
#include "compositor.hpp"
#include "timeline.hpp"
#include <map>
#include <string>

namespace anime {

struct Layer {
    const Frame* frame = nullptr;
    int x = 0;
    int y = 0;
    float opacity = 1.0f;
};

// Composites active visual clips at `time` in track order (higher tracks on top).
Frame compose_timeline(const Timeline& timeline, double time,
                       int width, int height,
                       const std::map<std::string, Frame>& frames,
                       RGBA background = {0, 0, 0, 255},
                       const std::string& font_path = "");

}  // namespace anime
