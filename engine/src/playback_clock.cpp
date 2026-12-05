#include "playback_clock.hpp"
#include <algorithm>

namespace anime {

void PlaybackClock::start(double position, double rate) {
    anchor_ = std::max(0.0, position);
    rate_ = std::clamp(rate, 0.1, 8.0);
    started_ = Clock::now();
}

void PlaybackClock::stop() {
    if (started_) anchor_ = position();
    started_.reset();
}

void PlaybackClock::seek(double position) {
    anchor_ = std::max(0.0, position);
    if (started_) started_ = Clock::now();
}

double PlaybackClock::position() const {
    if (!started_) return anchor_;
    const auto elapsed = std::chrono::duration<double>(
        Clock::now() - *started_).count();
    return anchor_ + elapsed * rate_;
}

}  // namespace anime
