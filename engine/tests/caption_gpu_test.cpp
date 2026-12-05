#include "../src/gpu_renderer.hpp"
#include "../src/text_renderer.hpp"
#include <windows.h>
#include <cassert>
#include <iostream>

LRESULT CALLBACK cproc(HWND h, UINT m, WPARAM w, LPARAM l) {
    return DefWindowProc(h, m, w, l);
}

int main() {
    auto frame = anime::solid_frame(320, 120, {10, 10, 20, 255});
    anime::render_text_block(
        frame, "Native caption rendered on the GPU surface", 12, 20,
        290, 22.0f, 6.0f, {255, 255, 255, 255}, {0, 0, 0, 255},
        "C:/Windows/Fonts/segoeui.ttf");

    WNDCLASSW wc{};
    wc.lpfnWndProc = cproc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"AnimeCaptionGpu";
    RegisterClassW(&wc);
    HWND hwnd = CreateWindowExW(0, wc.lpszClassName, L"caption",
                                WS_OVERLAPPEDWINDOW, 0, 0, 320, 120,
                                nullptr, nullptr, wc.hInstance, nullptr);
    assert(hwnd);
    anime::GpuRenderer gpu;
    assert(gpu.initialize(320, 120));
    assert(gpu.create_swapchain(hwnd, 320, 120));
    assert(gpu.present_texture(frame));
    DestroyWindow(hwnd);
    std::cout << "caption -> GPU -> present: passed\n";
    return 0;
}
