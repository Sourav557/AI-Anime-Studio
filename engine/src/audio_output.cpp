#include "audio_output.hpp"
#define MINIAUDIO_IMPLEMENTATION
#include "../third_party/miniaudio.h"
#include <atomic>
#include <cstring>
#include <mutex>
#include <vector>

namespace anime {

struct WasapiOutput::Impl {
    ma_device device{};
    bool initialized = false;
    bool running = false;
    std::mutex mutex;
    std::vector<float> samples;
    std::atomic<size_t> cursor{0};

    static void callback(ma_device* device, void* output,
                         const void*, ma_uint32 frames) {
        auto* self = static_cast<Impl*>(device->pUserData);
        auto* out = static_cast<float*>(output);
        std::lock_guard<std::mutex> lock(self->mutex);
        const size_t position = self->cursor.load();
        const size_t remaining = self->samples.size() - position;
        const size_t count = std::min<size_t>(frames, remaining);
        if (count) std::memcpy(out, self->samples.data() + position,
                               count * sizeof(float));
        if (count < frames)
            std::memset(out + count, 0, (frames - count) * sizeof(float));
        self->cursor.store(position + count);
    }
};

WasapiOutput::WasapiOutput() : impl_(std::make_unique<Impl>()) {}
WasapiOutput::~WasapiOutput() { stop(); }

bool WasapiOutput::start() {
    if (impl_->initialized) return true;
    ma_device_config config = ma_device_config_init(ma_device_type_playback);
    config.playback.format = ma_format_f32;
    config.playback.channels = 1;
    config.sampleRate = kSampleRate;
    config.dataCallback = Impl::callback;
    config.pUserData = impl_.get();
    if (ma_device_init(nullptr, &config, &impl_->device) != MA_SUCCESS)
        return false;
    impl_->initialized = true;
    if (ma_device_start(&impl_->device) != MA_SUCCESS) {
        ma_device_uninit(&impl_->device);
        impl_->initialized = false;
        return false;
    }
    impl_->running = true;
    return true;
}

void WasapiOutput::stop() {
    if (impl_->initialized) {
        ma_device_stop(&impl_->device);
        ma_device_uninit(&impl_->device);
        impl_->initialized = false;
        impl_->running = false;
    }
}

bool WasapiOutput::play(const AudioBuffer& buffer) {
    if (!start()) return false;
    {
        std::lock_guard<std::mutex> lock(impl_->mutex);
        impl_->samples = buffer.samples;
        impl_->cursor.store(0);
    }
    return true;
}

bool WasapiOutput::is_playing() const { return impl_->running; }

}  // namespace anime
