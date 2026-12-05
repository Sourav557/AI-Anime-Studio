#include "audio_loader.hpp"
#include "audio_output.hpp"
#include <memory>
#include <string>

namespace {
struct EngineState {
    anime::WasapiOutput output;
    anime::AudioBuffer buffer;
    bool playing = false;
};
EngineState& state() {
    static EngineState instance;
    return instance;
}
}  // namespace

extern "C" {

#if defined(_WIN32)
#define ANIME_API __declspec(dllexport)
#else
#define ANIME_API
#endif

ANIME_API const char* anime_engine_version() {
    return "0.1.0";
}

ANIME_API int anime_engine_play_wav(const char* path) {
    if (!path) return 0;
    try {
        auto& engine = state();
        engine.output.stop();
        engine.buffer = anime::load_wav(path);
        if (engine.buffer.samples.empty()) return 0;
        engine.playing = engine.output.play(engine.buffer);
        return engine.playing ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

ANIME_API void anime_engine_stop() {
    auto& engine = state();
    engine.output.stop();
    engine.playing = false;
}

ANIME_API int anime_engine_is_playing() {
    return state().playing ? 1 : 0;
}

}  // extern "C"
