#pragma once
#include "compositor.hpp"
#include <string>

namespace anime {

// Rasterizes UTF-8/ASCII text into a Frame using a TTF font.
void render_text(Frame& frame, const std::string& text, int x, int y,
                 float pixel_height, RGBA color,
                 const std::string& font_path);

}  // namespace anime
