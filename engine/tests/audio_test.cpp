#include "../src/audio_mixer.hpp"
#include <cassert>
#include <cmath>
#include <iostream>

using namespace anime;

int main() {
    auto tone = generate_sine(440.0, 1.0, 0.25f);
    assert(tone.samples.size() == 48000);
    assert(std::fabs(tone.samples[12000]) <= 0.26f);

    AudioMixer mixer;
    AudioClip a{"a", 0.0, 0.0, 0.5f, &tone};
    AudioClip b{"b", 0.0, 0.0, 0.5f, &tone};
    auto mixed = mixer.mix({a, b}, 0.0, 0.5);
    assert(mixed.samples.size() == 24000);
    assert(std::fabs(mixed.samples[1000]) <= 0.5f);

    AudioClip delayed{"c", 0.25, 0.0, 1.0f, &tone};
    auto range = mixer.mix({delayed}, 0.0, 0.5);
    for (size_t i = 0; i < 12000; ++i) assert(range.samples[i] == 0.0f);
    assert(std::fabs(range.samples[13000]) > 0.0f);

    auto half = mixer.mix({a}, 0.25, 0.75);
    assert(half.samples.size() == 24000);
    assert(std::fabs(half.samples[0]) > 0.0f);

    std::cout << "native audio tests: 4 passed\n";
    return 0;
}
