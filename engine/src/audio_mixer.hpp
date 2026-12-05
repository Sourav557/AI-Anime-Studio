#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace anime {

constexpr int kSampleRate = 48000;

struct AudioBuffer {
    std::vector<float> samples;  // mono float32, 48 kHz
};

struct AudioClip {
    std::string id;
    double start = 0.0;          // timeline seconds
    double offset = 0.0;         // source seconds
    float gain = 1.0f;
    const AudioBuffer* source = nullptr;
};

class AudioMixer {
public:
    // Mixes [start, end) seconds into a mono buffer at kSampleRate.
    AudioBuffer mix(const std::vector<AudioClip>& clips,
                    double start, double end) const;

    // Adds a clip into an existing output buffer; exposed for streaming.
    void add(std::vector<float>& output, const AudioClip& clip,
             double range_start) const;
};

AudioBuffer generate_sine(double frequency, double seconds, float gain = 0.2f);

}  // namespace anime
