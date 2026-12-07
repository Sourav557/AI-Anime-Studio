#include "../src/timeline_compositor.hpp"
#include <cassert>
#include <iostream>

int main() {
    anime::Timeline timeline({
        anime::Clip{"a", 0, 0.0, 2.0},
        anime::Clip{"b", 1, 1.0, 2.0},
    });
    std::map<std::string, anime::Frame> frames;
    frames["a"] = anime::solid_frame(10, 10, {255, 0, 0, 255});
    frames["b"] = anime::solid_frame(10, 10, {0, 255, 0, 255});

    auto first = anime::compose_timeline(
        timeline, 0.5, 10, 10, frames);
    assert(first.pixels[0] == 255 && first.pixels[1] == 0);

    auto second = anime::compose_timeline(
        timeline, 1.5, 10, 10, frames);
    assert(second.pixels[1] == 255);

    auto empty = anime::compose_timeline(
        timeline, 5.0, 10, 10, frames);
    assert(empty.pixels[0] == 0);

    anime::Clip low{"low", 0, 0.0, 2.0};
    low.opacity = 1.0f;
    anime::Clip high{"high", 1, 0.0, 2.0};
    high.x = 2;
    high.y = 0;
    high.opacity = 0.5f;
    anime::Timeline layered({low, high});
    std::map<std::string, anime::Frame> layered_frames;
    layered_frames["low"] = anime::solid_frame(10, 10, {255, 0, 0, 255});
    layered_frames["high"] = anime::solid_frame(3, 3, {0, 0, 255, 255});
    auto composed = anime::compose_timeline(
        layered, 0.5, 10, 10, layered_frames);
    const size_t at = (0 * 10 + 2) * 4;
    assert(composed.pixels[at] > 100 && composed.pixels[at] < 160);
    assert(composed.pixels[at + 2] > 100);
    assert(composed.pixels[0] == 255 && composed.pixels[2] == 0);

    std::cout << "native timeline compositor: 5 passed\n";
    return 0;
}
