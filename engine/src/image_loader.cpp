#include "image_loader.hpp"
#define STB_IMAGE_IMPLEMENTATION
#include "../third_party/stb_image.h"
#include <stdexcept>

namespace anime {

Frame load_image(const std::string& path) {
    stbi_set_flip_vertically_on_load(0);
    int width = 0, height = 0, channels = 0;
    unsigned char* data = stbi_load(path.c_str(), &width, &height,
                                    &channels, 4);
    if (!data)
        throw std::runtime_error("cannot decode image: " + path + ": " +
                                 stbi_failure_reason());
    Frame frame;
    frame.width = width;
    frame.height = height;
    frame.pixels.assign(data, data + static_cast<size_t>(width) * height * 4);
    stbi_image_free(data);
    return frame;
}

}  // namespace anime
