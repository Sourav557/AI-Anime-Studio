#include "compositor.hpp"
#include <algorithm>
#include <cmath>

namespace anime {

Frame::Frame(int w, int h, RGBA color) : width(std::max(0, w)),
                                        height(std::max(0, h)) {
    pixels.resize(static_cast<size_t>(width) * height * 4);
    for (size_t index = 0; index < pixels.size(); index += 4) {
        pixels[index] = color.r;
        pixels[index + 1] = color.g;
        pixels[index + 2] = color.b;
        pixels[index + 3] = color.a;
    }
}

Frame solid_frame(int width, int height, RGBA color) {
    return Frame(width, height, color);
}

void blend(Frame& destination, const Frame& source, int x, int y,
           float opacity) {
    if (destination.empty() || source.empty() || opacity <= 0.0f) return;
    opacity = std::clamp(opacity, 0.0f, 1.0f);
    for (int sy = 0; sy < source.height; ++sy) {
        const int dy = y + sy;
        if (dy < 0 || dy >= destination.height) continue;
        for (int sx = 0; sx < source.width; ++sx) {
            const int dx = x + sx;
            if (dx < 0 || dx >= destination.width) continue;
            const size_t si = (static_cast<size_t>(sy) * source.width + sx) * 4;
            const size_t di = (static_cast<size_t>(dy) * destination.width + dx) * 4;
            const float sa = (source.pixels[si + 3] / 255.0f) * opacity;
            if (sa <= 0.0f) continue;
            const float inv = 1.0f - sa;
            for (int channel = 0; channel < 3; ++channel) {
                destination.pixels[di + channel] = static_cast<uint8_t>(
                    std::clamp(source.pixels[si + channel] * sa +
                               destination.pixels[di + channel] * inv,
                               0.0f, 255.0f));
            }
            destination.pixels[di + 3] = static_cast<uint8_t>(
                std::clamp((sa + destination.pixels[di + 3] / 255.0f * inv)
                           * 255.0f, 0.0f, 255.0f));
        }
    }
}

}  // namespace anime
