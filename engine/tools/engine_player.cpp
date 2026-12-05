#include "../src/audio_loader.hpp"
#include "../src/audio_output.hpp"
#include <chrono>
#include <iostream>
#include <thread>

int main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << "usage: engine_player <wav>\n";
        return 2;
    }
    try {
        auto buffer = anime::load_wav(argv[1]);
        anime::WasapiOutput output;
        if (!output.play(buffer)) {
            std::cerr << "audio device unavailable\n";
            return 3;
        }
        std::cout << "playing\n" << std::flush;
        const auto duration = std::chrono::milliseconds(
            static_cast<int>(buffer.samples.size() * 1000 / anime::kSampleRate));
        std::this_thread::sleep_for(duration);
        output.stop();
        return 0;
    } catch (const std::exception& exc) {
        std::cerr << exc.what() << "\n";
        return 4;
    }
}
