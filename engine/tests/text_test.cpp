#include "../src/text_renderer.hpp"
#include <cassert>
#include <iostream>

int main() {
    auto frame = anime::solid_frame(240, 64, {0, 0, 0, 255});
    anime::render_text(frame, "Hello recap", 8, 12, 32.0f,
                       {255, 255, 255, 255},
                       "C:/Windows/Fonts/segoeui.ttf");
    int lit = 0;
    for (size_t index = 0; index < frame.pixels.size(); index += 4)
        if (frame.pixels[index] > 20) ++lit;
    assert(lit > 100);
    std::cout << "native text renderer: " << lit << " lit pixels\n";
    return 0;
}
