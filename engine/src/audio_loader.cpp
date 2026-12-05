#include "audio_loader.hpp"
#include <cstdint>
#include <cstring>
#include <fstream>
#include <stdexcept>
#include <vector>

namespace anime {

namespace {
uint32_t read_u32(const unsigned char* p) {
    return static_cast<uint32_t>(p[0]) | (static_cast<uint32_t>(p[1]) << 8) |
           (static_cast<uint32_t>(p[2]) << 16) |
           (static_cast<uint32_t>(p[3]) << 24);
}
uint16_t read_u16(const unsigned char* p) {
    return static_cast<uint16_t>(p[0] | (p[1] << 8));
}
}  // namespace

AudioBuffer load_wav(const std::string& path) {
    std::ifstream file(path, std::ios::binary);
    if (!file) throw std::runtime_error("cannot open wav: " + path);
    std::vector<unsigned char> data((std::istreambuf_iterator<char>(file)),
                                   std::istreambuf_iterator<char>());
    if (data.size() < 44 || std::memcmp(data.data(), "RIFF", 4) != 0 ||
        std::memcmp(data.data() + 8, "WAVE", 4) != 0)
        throw std::runtime_error("not a RIFF/WAVE file");

    uint16_t channels = 0, bits = 0, format = 0;
    uint32_t rate = 0;
    size_t offset = 12;
    const unsigned char* pcm = nullptr;
    size_t pcm_size = 0;
    while (offset + 8 <= data.size()) {
        const char* id = reinterpret_cast<const char*>(data.data() + offset);
        const uint32_t size = read_u32(data.data() + offset + 4);
        const size_t body = offset + 8;
        if (std::memcmp(id, "fmt ", 4) == 0 && body + 16 <= data.size()) {
            format = read_u16(data.data() + body);
            channels = read_u16(data.data() + body + 2);
            rate = read_u32(data.data() + body + 4);
            bits = read_u16(data.data() + body + 14);
        } else if (std::memcmp(id, "data", 4) == 0) {
            pcm = data.data() + body;
            pcm_size = std::min<size_t>(size, data.size() - body);
        }
        offset = body + size + (size & 1);
    }
    if (!pcm || channels == 0 || rate == 0)
        throw std::runtime_error("wav missing fmt/data");
    if (format != 1 && format != 3)
        throw std::runtime_error("unsupported wav codec");
    if (bits != 16 && bits != 32)
        throw std::runtime_error("unsupported wav bit depth");

    const size_t bytes_per_sample = bits / 8;
    const size_t frame_bytes = bytes_per_sample * channels;
    const size_t frames = pcm_size / frame_bytes;
    std::vector<float> mono(frames, 0.0f);
    for (size_t frame = 0; frame < frames; ++frame) {
        float sum = 0.0f;
        for (uint16_t channel = 0; channel < channels; ++channel) {
            const unsigned char* sample =
                pcm + frame * frame_bytes + channel * bytes_per_sample;
            if (bits == 16)
                sum += static_cast<int16_t>(read_u16(sample)) / 32768.0f;
            else {
                float value = 0.0f;
                std::memcpy(&value, sample, sizeof(float));
                sum += value;
            }
        }
        mono[frame] = sum / channels;
    }

    if (rate == kSampleRate) return AudioBuffer{std::move(mono)};
    const double ratio = static_cast<double>(kSampleRate) / rate;
    const size_t output_frames = static_cast<size_t>(frames * ratio);
    std::vector<float> resampled(output_frames, 0.0f);
    for (size_t index = 0; index < output_frames; ++index) {
        const double source = index / ratio;
        const size_t left = std::min<size_t>(
            static_cast<size_t>(source), frames - 1);
        const size_t right = std::min<size_t>(left + 1, frames - 1);
        const float fraction = static_cast<float>(source - left);
        resampled[index] = mono[left] * (1.0f - fraction) +
                           mono[right] * fraction;
    }
    return AudioBuffer{std::move(resampled)};
}

}  // namespace anime
