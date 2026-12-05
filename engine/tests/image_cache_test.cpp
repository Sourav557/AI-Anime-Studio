#include "../src/frame_cache.hpp"
#include "../src/image_loader.hpp"
#include <cassert>
#include <iostream>
#include <memory>

int main() {
    auto frame = anime::load_image("acceptance/pilot_5.png");
    assert(frame.width > 0);
    assert(frame.height > 0);
    assert(frame.pixels.size() ==
           static_cast<size_t>(frame.width) * frame.height * 4);

    anime::FrameCache cache(2);
    cache.put("a", std::make_shared<anime::Frame>(frame));
    cache.put("b", std::make_shared<anime::Frame>(frame));
    assert(cache.get("a") != nullptr);
    cache.put("c", std::make_shared<anime::Frame>(frame));
    assert(cache.size() == 2);
    assert(cache.get("b") == nullptr);

    std::cout << "native image/cache tests: 4 passed\n";
    return 0;
}
