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

    std::cout << "native timeline compositor: 3 passed\n";
    return 0;
}
