#include "../src/audio_loader.hpp"
#include "../src/playback_clock.hpp"
#include <cassert>
#include <chrono>
#include <cmath>
#include <iostream>
#include <thread>

int main() {
    auto buffer = anime::load_wav("engine/tests/tone.wav");
    assert(buffer.samples.size() >= 47900);
    assert(buffer.samples.size() <= 48100);
    float peak = 0.0f;
    for (float value : buffer.samples) peak = std::max(peak, std::abs(value));
    assert(peak > 0.05f);

    anime::PlaybackClock clock;
    clock.start(2.0);
    std::this_thread::sleep_for(std::chrono::milliseconds(30));
    assert(clock.position() > 2.0);
    clock.stop();
    const double stopped = clock.position();
    std::this_thread::sleep_for(std::chrono::milliseconds(10));
    assert(clock.position() == stopped);
    clock.seek(5.0);
    assert(clock.position() == 5.0);

    std::cout << "native audio loader/clock: 4 passed\n";
    return 0;
}
