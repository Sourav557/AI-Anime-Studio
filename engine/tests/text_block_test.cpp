#include "../src/text_renderer.hpp"
#include <cassert>
#include <iostream>

int main() {
    auto frame = anime::solid_frame(220, 120, {0, 0, 0, 255});
    anime::render_text_block(
        frame, "A long caption that should wrap onto several lines cleanly",
        10, 10, 180, 22.0f, 8.0f, {255, 255, 255, 255},
        {0, 0, 0, 255}, "C:/Windows/Fonts/segoeui.ttf");
    int lit = 0;
    for (size_t index = 0; index < frame.pixels.size(); index += 4)
        if (frame.pixels[index] > 20) ++lit;
    assert(lit > 200);
    std::cout << "native caption block: " << lit << " lit pixels\n";
    return 0;
}
