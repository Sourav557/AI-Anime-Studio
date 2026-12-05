#include "audio_mixer.hpp"
#include <algorithm>
#include <cmath>

namespace anime {

namespace {
constexpr double kPi = 3.14159265358979323846;
}

AudioBuffer AudioMixer::mix(const std::vector<AudioClip>& clips,
                            double start, double end) const {
    const int count = std::max(0, static_cast<int>(
        std::llround((std::max(end, start) - std::max(0.0, start))
                     * kSampleRate)));
    std::vector<float> output(static_cast<size_t>(count), 0.0f);
    for (const auto& clip : clips) add(output, clip, start);
    return AudioBuffer{std::move(output)};
}

void AudioMixer::add(std::vector<float>& output, const AudioClip& clip,
                     double range_start) const {
    if (!clip.source || clip.source->samples.empty() || output.empty()) return;
    const auto& source = clip.source->samples;
    const size_t source_offset = static_cast<size_t>(
        std::max(0.0, clip.offset) * kSampleRate);
    const double clip_start = std::max(clip.start, range_start);
    const int output_offset = std::max(0, static_cast<int>(
        std::llround((clip_start - range_start) * kSampleRate)));
    size_t source_index = source_offset;
    if (clip.start < range_start) {
        source_index += static_cast<size_t>(
            std::llround((range_start - clip.start) * kSampleRate));
    }
    for (int index = output_offset;
         index < static_cast<int>(output.size()) && source_index < source.size();
         ++index, ++source_index) {
        output[static_cast<size_t>(index)] +=
            std::clamp(source[source_index] * clip.gain, -1.0f, 1.0f);
    }
}

AudioBuffer generate_sine(double frequency, double seconds, float gain) {
    const int count = std::max(0, static_cast<int>(seconds * kSampleRate));
    AudioBuffer buffer;
    buffer.samples.resize(static_cast<size_t>(count));
    for (int index = 0; index < count; ++index) {
        buffer.samples[static_cast<size_t>(index)] = gain * static_cast<float>(
            std::sin(2.0 * kPi * frequency * index / kSampleRate));
    }
    return buffer;
}

}  // namespace anime
