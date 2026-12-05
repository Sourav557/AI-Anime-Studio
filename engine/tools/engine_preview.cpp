#include "../src/gpu_renderer.hpp"
#include "../src/image_loader.hpp"
#include <windows.h>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <string>
#include <thread>

LRESULT CALLBACK preview_proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    return DefWindowProc(h, m, w, l);
}

int main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << "usage: engine_preview <image> [ms]\n";
        return 2;
    }
    int duration = 2500;
    HWND parent = nullptr;
    for (int i = 2; i < argc; ++i) {
        if (std::string(argv[i]) == "--parent" && i + 1 < argc) {
            parent = reinterpret_cast<HWND>(
                static_cast<uintptr_t>(std::strtoull(argv[++i], nullptr, 10)));
        } else {
            duration = std::atoi(argv[i]);
        }
    }
    try {
        auto frame = anime::load_image(argv[1]);
        WNDCLASSW wc{};
        wc.lpfnWndProc = preview_proc;
        wc.hInstance = GetModuleHandleW(nullptr);
        wc.lpszClassName = L"AnimeNativePreview";
        RegisterClassW(&wc);
        const DWORD style = parent ? (WS_POPUP | WS_VISIBLE)
                                   : WS_OVERLAPPEDWINDOW;
        HWND hwnd = CreateWindowExW(
            0, wc.lpszClassName, L"Anime Native Preview",
            style, 0, 0, frame.width, frame.height,
            nullptr, nullptr, wc.hInstance, nullptr);
        if (!hwnd) { std::cerr << "CreateWindow failed: " << GetLastError() << "\n"; return 3; }
        if (parent) {
            SetParent(hwnd, parent);
            SetWindowLongPtrW(hwnd, GWL_STYLE, WS_CHILD | WS_VISIBLE);
            SetWindowPos(hwnd, nullptr, 0, 0, frame.width, frame.height,
                         SWP_NOZORDER | SWP_FRAMECHANGED | SWP_SHOWWINDOW);
        }
        ShowWindow(hwnd, SW_SHOW);
        UpdateWindow(hwnd);
        anime::GpuRenderer gpu;
        if (!gpu.initialize(frame.width, frame.height) ||
            !gpu.create_swapchain(hwnd, frame.width, frame.height) ||
            !gpu.present_texture(frame)) {
            DestroyWindow(hwnd);
            std::cerr << "GPU preview failed\n";
            return 4;
        }
        const auto end = std::chrono::steady_clock::now() +
                         std::chrono::milliseconds(duration);
        while (std::chrono::steady_clock::now() < end) {
            MSG msg{};
            while (PeekMessageW(&msg, hwnd, 0, 0, PM_REMOVE)) {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
            gpu.present_texture(frame);
            std::this_thread::sleep_for(std::chrono::milliseconds(16));
        }
        DestroyWindow(hwnd);
        std::cout << "native preview presented\n";
        return 0;
    } catch (const std::exception& exc) {
        std::cerr << exc.what() << "\n";
        return 5;
    }
}

