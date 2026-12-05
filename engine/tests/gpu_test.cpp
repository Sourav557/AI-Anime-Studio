#include "../src/gpu_renderer.hpp"
#include <cassert>
#include <iostream>

int main() {
    anime::GpuRenderer gpu;
    if (!gpu.initialize(8, 8)) {
        std::cout << "native GPU unavailable\n";
        return 0;
    }
    auto frame = anime::solid_frame(8, 8, {10, 20, 30, 255});
    assert(gpu.upload(frame));
    assert(gpu.clear({255, 0, 0, 255}));
    anime::Frame out;
    assert(gpu.readback(out));
    assert(out.width == 8 && out.height == 8);
    assert(out.pixels[0] == 255);
    std::cout << "native GPU upload/clear/readback: passed\n";
    return 0;
}
