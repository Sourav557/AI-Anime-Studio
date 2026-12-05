#include "../src/text_renderer.hpp"
#include <iostream>

int main() {
    auto frame = anime::solid_frame(320, 180, {20, 20, 20, 255});
    anime::render_text_block(frame, "HELLO", 19, 146, 281, 14.0f, 3.5f,
                             {255, 255, 255, 255}, {0, 0, 0, 255},
                             "C:/Windows/Fonts/segoeui.ttf");
    int lit = 0;
    for (size_t i = 0; i < frame.pixels.size(); i += 4)
        if (frame.pixels[i] > 200) ++lit;
    std::cout << "lit=" << lit << "\n";
    return 0;
}
