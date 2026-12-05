#include "gpu_renderer.hpp"
#include <d3d11.h>
#include <dxgi.h>
#include <stdexcept>
#include <cstring>
#include <cstdint>

namespace anime {

struct GpuRenderer::Impl {
    ID3D11Device* device = nullptr;
    ID3D11DeviceContext* context = nullptr;
    ID3D11Texture2D* texture = nullptr;
    ID3D11RenderTargetView* target = nullptr;
    ID3D11Texture2D* staging = nullptr;
    IDXGISwapChain* swapchain = nullptr;
    ID3D11RenderTargetView* swap_target = nullptr;
    int width = 0;
    int height = 0;

    void release() {
        if (swap_target) { swap_target->Release(); swap_target = nullptr; }
        if (swapchain) { swapchain->Release(); swapchain = nullptr; }
        if (staging) { staging->Release(); staging = nullptr; }
        if (target) { target->Release(); target = nullptr; }
        if (texture) { texture->Release(); texture = nullptr; }
        if (context) { context->Release(); context = nullptr; }
        if (device) { device->Release(); device = nullptr; }
    }
};

GpuRenderer::GpuRenderer() : impl_(std::make_unique<Impl>()) {}
GpuRenderer::~GpuRenderer() { if (impl_) impl_->release(); }

bool GpuRenderer::initialize(int width, int height) {
    if (width <= 0 || height <= 0) return false;
    impl_->release();
    UINT flags = D3D11_CREATE_DEVICE_BGRA_SUPPORT;
    D3D_FEATURE_LEVEL level;
    HRESULT hr = D3D11CreateDevice(
        nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, flags, nullptr, 0,
        D3D11_SDK_VERSION, &impl_->device, &level, &impl_->context);
    if (FAILED(hr)) {
        hr = D3D11CreateDevice(
            nullptr, D3D_DRIVER_TYPE_WARP, nullptr, flags, nullptr, 0,
            D3D11_SDK_VERSION, &impl_->device, &level, &impl_->context);
    }
    if (FAILED(hr)) return false;

    D3D11_TEXTURE2D_DESC desc{};
    desc.Width = static_cast<UINT>(width);
    desc.Height = static_cast<UINT>(height);
    desc.MipLevels = 1;
    desc.ArraySize = 1;
    desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.Usage = D3D11_USAGE_DEFAULT;
    desc.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
    if (FAILED(impl_->device->CreateTexture2D(
            &desc, nullptr, &impl_->texture))) return false;
    if (FAILED(impl_->device->CreateRenderTargetView(
            impl_->texture, nullptr, &impl_->target))) return false;

    D3D11_TEXTURE2D_DESC staging = desc;
    staging.Usage = D3D11_USAGE_STAGING;
    staging.BindFlags = 0;
    staging.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    if (FAILED(impl_->device->CreateTexture2D(
            &staging, nullptr, &impl_->staging))) return false;
    impl_->width = width;
    impl_->height = height;
    return true;
}

bool GpuRenderer::upload(const Frame& frame) {
    if (!impl_->texture || frame.width != impl_->width ||
        frame.height != impl_->height || frame.pixels.size() !=
            static_cast<size_t>(impl_->width) * impl_->height * 4)
        return false;
    impl_->context->UpdateSubresource(
        impl_->texture, 0, nullptr, frame.pixels.data(),
        static_cast<UINT>(impl_->width * 4), 0);
    return true;
}

bool GpuRenderer::clear(RGBA color) {
    if (!impl_->target) return false;
    const float rgba[4] = {color.r / 255.0f, color.g / 255.0f,
                           color.b / 255.0f, color.a / 255.0f};
    impl_->context->ClearRenderTargetView(impl_->target, rgba);
    return true;
}

bool GpuRenderer::readback(Frame& out) {
    if (!impl_->staging || !impl_->texture) return false;
    impl_->context->CopyResource(impl_->staging, impl_->texture);
    D3D11_MAPPED_SUBRESOURCE mapped{};
    if (FAILED(impl_->context->Map(
            impl_->staging, 0, D3D11_MAP_READ, 0, &mapped))) return false;
    out.width = impl_->width;
    out.height = impl_->height;
    out.pixels.resize(static_cast<size_t>(impl_->width) * impl_->height * 4);
    for (int row = 0; row < impl_->height; ++row) {
        std::memcpy(out.pixels.data() + static_cast<size_t>(row) * impl_->width * 4,
                    static_cast<const uint8_t*>(mapped.pData) +
                        static_cast<size_t>(row) * mapped.RowPitch,
                    static_cast<size_t>(impl_->width) * 4);
    }
    impl_->context->Unmap(impl_->staging, 0);
    return true;
}

bool GpuRenderer::create_swapchain(void* hwnd, int width, int height) {
    if (!impl_->device || !hwnd || width <= 0 || height <= 0) return false;
    DXGI_SWAP_CHAIN_DESC desc{};
    desc.BufferCount = 1;
    desc.BufferDesc.Width = static_cast<UINT>(width);
    desc.BufferDesc.Height = static_cast<UINT>(height);
    desc.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.BufferDesc.RefreshRate.Numerator = 60;
    desc.BufferDesc.RefreshRate.Denominator = 1;
    desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    desc.OutputWindow = static_cast<HWND>(hwnd);
    desc.SampleDesc.Count = 1;
    desc.Windowed = TRUE;
    desc.SwapEffect = DXGI_SWAP_EFFECT_DISCARD;

    IDXGIDevice* dxgi_device = nullptr;
    IDXGIAdapter* adapter = nullptr;
    IDXGIFactory* factory = nullptr;
    bool ok = false;
    if (SUCCEEDED(impl_->device->QueryInterface(
            __uuidof(IDXGIDevice), reinterpret_cast<void**>(&dxgi_device))) &&
        SUCCEEDED(dxgi_device->GetAdapter(&adapter)) &&
        SUCCEEDED(adapter->GetParent(__uuidof(IDXGIFactory),
                                     reinterpret_cast<void**>(&factory))) &&
        SUCCEEDED(factory->CreateSwapChain(
            impl_->device, &desc, &impl_->swapchain))) {
        ID3D11Texture2D* back = nullptr;
        if (SUCCEEDED(impl_->swapchain->GetBuffer(
                0, __uuidof(ID3D11Texture2D),
                reinterpret_cast<void**>(&back)))) {
            ok = SUCCEEDED(impl_->device->CreateRenderTargetView(
                back, nullptr, &impl_->swap_target));
            back->Release();
        }
    }
    if (factory) factory->Release();
    if (adapter) adapter->Release();
    if (dxgi_device) dxgi_device->Release();
    return ok;
}

bool GpuRenderer::present(RGBA color) {
    if (!impl_->swapchain || !impl_->swap_target) return false;
    const float rgba[4] = {color.r / 255.0f, color.g / 255.0f,
                           color.b / 255.0f, color.a / 255.0f};
    impl_->context->ClearRenderTargetView(impl_->swap_target, rgba);
    return SUCCEEDED(impl_->swapchain->Present(1, 0));
}

bool GpuRenderer::valid() const {
    return impl_ && impl_->device && impl_->target;
}

}  // namespace anime

