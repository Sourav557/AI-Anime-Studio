#include "gpu_renderer.hpp"
#include "image_loader.hpp"
#include <windows.h>
#include <memory>
#include <string>

namespace {
static std::string g_error;

struct PreviewState {
    HWND hwnd = nullptr;
    anime::GpuRenderer gpu;
    anime::Frame frame;
};

LRESULT CALLBACK preview_proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    return DefWindowProcW(h, m, w, l);
}
}  // namespace

extern "C" {

#if defined(_WIN32)
#define ANIME_PREVIEW_API __declspec(dllexport)
#else
#define ANIME_PREVIEW_API
#endif

ANIME_PREVIEW_API void* anime_preview_create(void* parent, const char* image,
                                              int width, int height) {
    try {
        auto state = std::make_unique<PreviewState>();
        g_error = "image";
        state->frame = anime::load_image(image);
        g_error = "window";
        WNDCLASSW wc{};
        wc.lpfnWndProc = preview_proc;
        wc.hInstance = GetModuleHandleW(nullptr);
        wc.lpszClassName = L"AnimeNativePreviewChild";
        RegisterClassW(&wc);
        state->hwnd = CreateWindowExW(
            0, wc.lpszClassName, L"preview", WS_CHILD | WS_VISIBLE,
            0, 0, width, height, static_cast<HWND>(parent), nullptr,
            wc.hInstance, nullptr);
        if (!state->hwnd) { g_error = "CreateWindow"; return nullptr; }
        g_error = "gpu";
        if (!state->gpu.initialize(state->frame.width, state->frame.height)) {
            g_error = state->gpu.last_error();
            DestroyWindow(state->hwnd);
            return nullptr;
        }
        if (!state->gpu.create_swapchain(state->hwnd, state->frame.width,
                                         state->frame.height) ||
            !state->gpu.present_texture(state->frame)) {
            g_error = "swapchain/present failed";
            DestroyWindow(state->hwnd);
            return nullptr;
        }
        ShowWindow(state->hwnd, SW_SHOW);
        return state.release();
    } catch (...) {
        return nullptr;
    }
}

ANIME_PREVIEW_API void anime_preview_resize(void* handle, int width,
                                            int height) {
    if (!handle) return;
    auto* state = static_cast<PreviewState*>(handle);
    SetWindowPos(state->hwnd, nullptr, 0, 0, width, height,
                 SWP_NOZORDER | SWP_SHOWWINDOW);
}

ANIME_PREVIEW_API const char* anime_preview_last_error() {
    return g_error.c_str();
}

ANIME_PREVIEW_API void anime_preview_destroy(void* handle) {
    if (!handle) return;
    auto* state = static_cast<PreviewState*>(handle);
    if (state->hwnd) DestroyWindow(state->hwnd);
    delete state;
}

}  // extern "C"



