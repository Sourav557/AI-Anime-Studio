#pragma once
#include <chrono>
#include <optional>

namespace anime {

class PlaybackClock {
public:
    void start(double position = 0.0, double rate = 1.0);
    void stop();
    void seek(double position);
    double position() const;
    bool running() const { return started_.has_value(); }
    double rate() const { return rate_; }

private:
    using Clock = std::chrono::steady_clock;
    double anchor_ = 0.0;
    double rate_ = 1.0;
    std::optional<Clock::time_point> started_;
};

}  // namespace anime
