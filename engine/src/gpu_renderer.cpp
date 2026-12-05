#include "gpu_renderer.hpp"
#include <d3d11.h>
#include <dxgi.h>
#include <windows.h>
#include <stdexcept>
#include <cstring>
#include <cstdint>

namespace anime {

namespace {
typedef HRESULT (WINAPI *CompileFn)(
    LPCVOID, SIZE_T, LPCSTR, const void*, void*, LPCSTR, LPCSTR,
    UINT, UINT, ID3DBlob**, ID3DBlob**);

const char* kShader = R"(
struct VSOut { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; };
VSOut vs(uint id : SV_VertexID) {
    float2 p[3] = { float2(-1,-1), float2(3,-1), float2(-1,3) };
    VSOut o;
    o.pos = float4(p[id], 0, 1);
    o.uv = float2((p[id].x + 1) * 0.5, 1 - (p[id].y + 1) * 0.5);
    return o;
}
Texture2D tex : register(t0);
SamplerState smp : register(s0);
float4 ps(VSOut i) : SV_Target { return tex.Sample(smp, i.uv); }
)";

ID3DBlob* compile(const char* entry, const char* target) {
    HMODULE lib = LoadLibraryW(L"d3dcompiler_47.dll");
    if (!lib) return nullptr;
    auto fn = reinterpret_cast<CompileFn>(
        GetProcAddress(lib, "D3DCompile"));
    if (!fn) return nullptr;
    ID3DBlob* code = nullptr;
    ID3DBlob* errors = nullptr;
    if (FAILED(fn(kShader, std::strlen(kShader), "shader", nullptr, nullptr,
                  entry, target, 0, 0, &code, &errors))) {
        if (errors) errors->Release();
        return nullptr;
    }
    if (errors) errors->Release();
    return code;
}
}  // namespace

struct GpuRenderer::Impl {
    ID3D11Device* device = nullptr;
    ID3D11DeviceContext* context = nullptr;
    ID3D11Texture2D* texture = nullptr;
    ID3D11RenderTargetView* target = nullptr;
    ID3D11ShaderResourceView* view = nullptr;
    ID3D11VertexShader* vertex_shader = nullptr;
    ID3D11PixelShader* pixel_shader = nullptr;
    ID3D11SamplerState* sampler = nullptr;
    ID3D11Texture2D* staging = nullptr;
    IDXGISwapChain* swapchain = nullptr;
    ID3D11RenderTargetView* swap_target = nullptr;
    int width = 0;
    int height = 0;
    std::string error;

    void fail(const char* text) { error = text; }

    void release() {
        if (sampler) { sampler->Release(); sampler = nullptr; }
        if (pixel_shader) { pixel_shader->Release(); pixel_shader = nullptr; }
        if (vertex_shader) { vertex_shader->Release(); vertex_shader = nullptr; }
        if (view) { view->Release(); view = nullptr; }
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
    if (FAILED(hr)) {
        impl_->fail("D3D11CreateDevice failed");
        return false;
    }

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
            &desc, nullptr, &impl_->texture))) {
        impl_->fail("CreateTexture2D failed");
        return false;
    }
    if (FAILED(impl_->device->CreateRenderTargetView(
            impl_->texture, nullptr, &impl_->target))) {
        impl_->fail("CreateRenderTargetView failed");
        return false;
    }
    if (FAILED(impl_->device->CreateShaderResourceView(
            impl_->texture, nullptr, &impl_->view))) {
        impl_->fail("CreateShaderResourceView failed");
        return false;
    }

    auto vs_code = compile("vs", "vs_5_0");
    auto ps_code = compile("ps", "ps_5_0");
    if (!vs_code || !ps_code) {
        if (vs_code) vs_code->Release();
        if (ps_code) ps_code->Release();
        impl_->fail("shader compile failed");
        return false;
    }
    const HRESULT vs_hr = impl_->device->CreateVertexShader(
        vs_code->GetBufferPointer(), vs_code->GetBufferSize(),
        nullptr, &impl_->vertex_shader);
    const HRESULT ps_hr = impl_->device->CreatePixelShader(
        ps_code->GetBufferPointer(), ps_code->GetBufferSize(),
        nullptr, &impl_->pixel_shader);
    vs_code->Release();
    ps_code->Release();
    if (FAILED(vs_hr) || FAILED(ps_hr)) {
        impl_->fail("CreateShader failed");
        return false;
    }

    D3D11_SAMPLER_DESC sampler{};
    sampler.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR;
    sampler.AddressU = D3D11_TEXTURE_ADDRESS_CLAMP;
    sampler.AddressV = D3D11_TEXTURE_ADDRESS_CLAMP;
    sampler.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
    sampler.ComparisonFunc = D3D11_COMPARISON_NEVER;
    sampler.MaxLOD = D3D11_FLOAT32_MAX;
    if (FAILED(impl_->device->CreateSamplerState(
            &sampler, &impl_->sampler))) {
        impl_->fail("CreateSamplerState failed");
        return false;
    }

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

bool GpuRenderer::present_texture(const Frame& frame) {
    if (!impl_->swapchain || !impl_->swap_target || !impl_->sampler ||
        !impl_->vertex_shader || !impl_->pixel_shader) return false;
    if (!upload(frame)) return false;
    D3D11_VIEWPORT viewport{};
    viewport.Width = static_cast<float>(impl_->width);
    viewport.Height = static_cast<float>(impl_->height);
    viewport.MaxDepth = 1.0f;
    ID3D11RenderTargetView* target = impl_->swap_target;
    impl_->context->OMSetRenderTargets(1, &target, nullptr);
    impl_->context->RSSetViewports(1, &viewport);
    ID3D11ShaderResourceView* view = impl_->view;
    ID3D11SamplerState* sampler = impl_->sampler;
    impl_->context->VSSetShader(impl_->vertex_shader, nullptr, 0);
    impl_->context->PSSetShader(impl_->pixel_shader, nullptr, 0);
    impl_->context->PSSetShaderResources(0, 1, &view);
    impl_->context->PSSetSamplers(0, 1, &sampler);
    impl_->context->IASetPrimitiveTopology(
        D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    impl_->context->Draw(3, 0);
    return SUCCEEDED(impl_->swapchain->Present(1, 0));
}

const char* GpuRenderer::last_error() const {
    return impl_ ? impl_->error.c_str() : "no renderer";
}

bool GpuRenderer::valid() const {
    return impl_ && impl_->device && impl_->target;
}

}  // namespace anime

