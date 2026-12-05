#pragma once
#include "compositor.hpp"
#include <string>

namespace anime {

// Rasterizes UTF-8/ASCII text into a Frame using a TTF font.
void render_text(Frame& frame, const std::string& text, int x, int y,
                 float pixel_height, RGBA color,
                 const std::string& font_path);

// Wraps at word boundaries and draws a shadowed caption block.
void render_text_block(Frame& frame, const std::string& text, int x, int y,
                       int max_width, float pixel_height, float line_gap,
                       RGBA color, RGBA shadow,
                       const std::string& font_path);

}  // namespace anime
