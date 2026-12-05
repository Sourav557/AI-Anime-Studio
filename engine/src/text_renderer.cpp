#include "text_renderer.hpp"
#define STB_TRUETYPE_IMPLEMENTATION
#include "../third_party/stb_truetype.h"
#include <fstream>
#include <stdexcept>
#include <vector>

namespace anime {

void render_text(Frame& frame, const std::string& text, int x, int y,
                 float pixel_height, RGBA color,
                 const std::string& font_path) {
    if (frame.empty() || text.empty()) return;
    std::ifstream file(font_path, std::ios::binary);
    if (!file) throw std::runtime_error("cannot open font: " + font_path);
    std::vector<unsigned char> data(
        (std::istreambuf_iterator<char>(file)),
        std::istreambuf_iterator<char>());
    stbtt_fontinfo font{};
    if (!stbtt_InitFont(&font, data.data(), 0))
        throw std::runtime_error("invalid font: " + font_path);
    const float scale = stbtt_ScaleForPixelHeight(&font, pixel_height);
    int ascent = 0, descent = 0, line_gap = 0;
    stbtt_GetFontVMetrics(&font, &ascent, &descent, &line_gap);
    const int baseline = y + static_cast<int>(ascent * scale);
    int pen = x;
    for (unsigned char ch : text) {
        int advance = 0, bearing = 0;
        stbtt_GetCodepointHMetrics(&font, ch, &advance, &bearing);
        int gw = 0, gh = 0, gx = 0, gy = 0;
        unsigned char* bitmap = stbtt_GetCodepointBitmap(
            &font, scale, scale, ch, &gw, &gh, &gx, &gy);
        if (bitmap) {
            const int origin_x = pen + gx;
            const int origin_y = baseline + gy;
            for (int row = 0; row < gh; ++row) {
                const int py = origin_y + row;
                if (py < 0 || py >= frame.height) continue;
                for (int col = 0; col < gw; ++col) {
                    const int px = origin_x + col;
                    if (px < 0 || px >= frame.width) continue;
                    const float alpha = bitmap[row * gw + col] / 255.0f;
                    const size_t index = (
                        static_cast<size_t>(py) * frame.width + px) * 4;
                    const float total = alpha * (color.a / 255.0f);
                    const float inv = 1.0f - total;
                    frame.pixels[index] = static_cast<uint8_t>(
                        color.r * total + frame.pixels[index] * inv);
                    frame.pixels[index + 1] = static_cast<uint8_t>(
                        color.g * total + frame.pixels[index + 1] * inv);
                    frame.pixels[index + 2] = static_cast<uint8_t>(
                        color.b * total + frame.pixels[index + 2] * inv);
                    frame.pixels[index + 3] = 255;
                }
            }
            stbtt_FreeBitmap(bitmap, nullptr);
        }
        pen += static_cast<int>(advance * scale);
    }
}

namespace {
float text_width(const stbtt_fontinfo& font, float scale,
                 const std::string& text) {
    float total = 0.0f;
    for (unsigned char ch : text) {
        int advance = 0, bearing = 0;
        stbtt_GetCodepointHMetrics(&font, ch, &advance, &bearing);
        total += advance * scale;
    }
    return total;
}
}  // namespace

void render_text_block(Frame& frame, const std::string& text, int x, int y,
                       int max_width, float pixel_height, float line_gap,
                       RGBA color, RGBA shadow,
                       const std::string& font_path) {
    if (frame.empty() || text.empty()) return;
    std::ifstream file(font_path, std::ios::binary);
    if (!file) throw std::runtime_error("cannot open font: " + font_path);
    std::vector<unsigned char> data(
        (std::istreambuf_iterator<char>(file)),
        std::istreambuf_iterator<char>());
    stbtt_fontinfo font{};
    if (!stbtt_InitFont(&font, data.data(), 0))
        throw std::runtime_error("invalid font: " + font_path);
    const float scale = stbtt_ScaleForPixelHeight(&font, pixel_height);
    std::vector<std::string> lines;
    std::string current;
    std::string word;
    auto flush = [&]() {
        if (!current.empty()) lines.push_back(current);
        current.clear();
    };
    for (size_t index = 0; index <= text.size(); ++index) {
        const char ch = index < text.size() ? text[index] : ' ';
        if (ch == ' ' || ch == '\n') {
            if (!word.empty()) {
                const std::string candidate =
                    current.empty() ? word : current + " " + word;
                if (text_width(font, scale, candidate) > max_width &&
                    !current.empty()) {
                    flush();
                    current = word;
                } else {
                    current = candidate;
                }
                word.clear();
            }
            if (ch == '\n') flush();
        } else {
            word.push_back(ch);
        }
    }
    flush();
    int line_y = y;
    for (const auto& line : lines) {
        render_text(frame, line, x + 2, line_y + 2, pixel_height, shadow,
                    font_path);
        render_text(frame, line, x, line_y, pixel_height, color, font_path);
        line_y += static_cast<int>(pixel_height + line_gap);
    }
}

}  // namespace anime
