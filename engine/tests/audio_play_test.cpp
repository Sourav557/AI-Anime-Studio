#include "../src/audio_output.hpp"
#include <chrono>
#include <iostream>
#include <thread>

int main() {
    anime::WasapiOutput output;
    auto tone = anime::generate_sine(440.0, 1.0, 0.15f);
    const bool ok = output.play(tone);
    std::cout << "play=" << ok << " playing=" << output.is_playing() << "\n";
    std::this_thread::sleep_for(std::chrono::milliseconds(800));
    output.stop();
    return ok ? 0 : 1;
}
