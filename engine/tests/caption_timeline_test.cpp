#include "../src/timeline_compositor.hpp"
#include <cassert>
#include <iostream>

int main() {
    anime::Timeline timeline({
        anime::Clip{"v", 0, 0.0, 5.0, "", 0.0, "video", "", ""},
        anime::Clip{"c", 3, 1.0, 2.0, "", 0.0, "caption", "", "HELLO"},
    });
    std::map<std::string, anime::Frame> frames;
    frames["v"] = anime::solid_frame(320, 180, {20, 20, 20, 255});
    auto lit_count = [](const anime::Frame& frame) {
        int count = 0;
        for (size_t i = 0; i < frame.pixels.size(); i += 4)
            if (frame.pixels[i] > 200) ++count;
        return count;
    };
    auto before = anime::compose_timeline(
        timeline, 0.5, 320, 180, frames, {0, 0, 0, 255},
        "C:/Windows/Fonts/segoeui.ttf");
    auto during = anime::compose_timeline(
        timeline, 1.5, 320, 180, frames, {0, 0, 0, 255},
        "C:/Windows/Fonts/segoeui.ttf");
    auto after = anime::compose_timeline(
        timeline, 4.0, 320, 180, frames, {0, 0, 0, 255},
        "C:/Windows/Fonts/segoeui.ttf");
    assert(lit_count(before) == 0);
    std::cout << "during lit=" << lit_count(during) << "\n";
    assert(lit_count(during) > 20);
    assert(lit_count(after) == 0);
    std::cout << "timeline caption: " << lit_count(during) << " lit\n";
    return 0;
}

