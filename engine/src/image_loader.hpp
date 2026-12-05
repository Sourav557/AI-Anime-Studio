#pragma once
#include "compositor.hpp"
#include <string>

namespace anime {

// Decodes PNG/JPEG/WebP into RGBA8, top-down.
Frame load_image(const std::string& path);

}  // namespace anime
