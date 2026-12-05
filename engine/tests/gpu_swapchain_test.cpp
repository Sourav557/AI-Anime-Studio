#include "../src/gpu_renderer.hpp"
#include <windows.h>
#include <cassert>
#include <iostream>

LRESULT CALLBACK proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    return DefWindowProc(h, m, w, l);
}

int main() {
    WNDCLASSW wc{};
    wc.lpfnWndProc = proc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"AnimeGpuTest";
    RegisterClassW(&wc);
    HWND hwnd = CreateWindowExW(0, wc.lpszClassName, L"gpu",
                                WS_OVERLAPPEDWINDOW, 0, 0, 320, 240,
                                nullptr, nullptr, wc.hInstance, nullptr);
    assert(hwnd);
    anime::GpuRenderer gpu;
    if (!gpu.initialize(8, 8)) {
        std::cout << "native GPU unavailable\n";
        return 0;
    }
    const bool chain = gpu.create_swapchain(hwnd, 320, 240);
    auto frame = anime::solid_frame(8, 8, {20, 40, 60, 255});
    const bool present = chain && gpu.present_texture(frame);
    DestroyWindow(hwnd);
    std::cout << "swapchain=" << chain << " present=" << present << "\n";
    return chain && present ? 0 : 1;
}


