#pragma once
#include "compositor.hpp"
#include <memory>

namespace anime {

class GpuRenderer {
public:
    GpuRenderer();
    ~GpuRenderer();
    GpuRenderer(const GpuRenderer&) = delete;
    GpuRenderer& operator=(const GpuRenderer&) = delete;

    bool initialize(int width, int height);
    bool upload(const Frame& frame);
    bool clear(RGBA color);
    bool readback(Frame& out);
    bool create_swapchain(void* hwnd, int width, int height);
    bool present(RGBA color);
    bool present_texture(const Frame& frame);
    bool valid() const;
    const char* last_error() const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}  // namespace anime
