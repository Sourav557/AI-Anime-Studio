#include "../src/compositor.hpp"
#include <cassert>
#include <iostream>

int main() {
    auto canvas = anime::solid_frame(100, 50, {0, 0, 0, 255});
    auto overlay = anime::solid_frame(10, 10, {255, 0, 0, 255});
    anime::blend(canvas, overlay, 5, 5, 1.0f);
    const size_t index = (5 * 100 + 5) * 4;
    assert(canvas.pixels[index] == 255);
    assert(canvas.pixels[index + 1] == 0);
    assert(canvas.pixels[0] == 0);

    auto clipped = anime::solid_frame(4, 4, {0, 255, 0, 255});
    anime::blend(canvas, clipped, -2, -2, 1.0f);
    assert(canvas.width == 100 && canvas.height == 50);

    auto transparent = anime::solid_frame(2, 2, {0, 0, 255, 0});
    anime::blend(canvas, transparent, 0, 0, 1.0f);
    assert(canvas.pixels[2] == 0);

    std::cout << "native compositor tests: 4 passed\n";
    return 0;
}
