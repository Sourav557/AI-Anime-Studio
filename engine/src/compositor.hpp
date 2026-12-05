#pragma once
#include <cstdint>
#include <vector>

namespace anime {

struct RGBA {
    uint8_t r = 0, g = 0, b = 0, a = 255;
};

struct Frame {
    int width = 0;
    int height = 0;
    std::vector<uint8_t> pixels;  // RGBA8, row-major

    Frame() = default;
    Frame(int w, int h, RGBA color = {});
    bool empty() const { return width <= 0 || height <= 0 || pixels.empty(); }
};

Frame solid_frame(int width, int height, RGBA color);

// Source-over blend of src at (x, y) with global opacity.
void blend(Frame& destination, const Frame& source, int x, int y,
           float opacity = 1.0f);

}  // namespace anime
