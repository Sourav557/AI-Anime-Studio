#pragma once
#include "audio_mixer.hpp"
#include <string>

namespace anime {

// Loads RIFF/WAVE PCM (16/32-bit or float32) and resamples to 48 kHz mono.
AudioBuffer load_wav(const std::string& path);

}  // namespace anime
