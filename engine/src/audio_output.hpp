#pragma once
#include "audio_mixer.hpp"
#include <memory>

namespace anime {

class WasapiOutput {
public:
    WasapiOutput();
    ~WasapiOutput();
    WasapiOutput(const WasapiOutput&) = delete;
    WasapiOutput& operator=(const WasapiOutput&) = delete;

    bool start();
    void stop();
    bool play(const AudioBuffer& buffer);
    bool is_playing() const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}  // namespace anime
