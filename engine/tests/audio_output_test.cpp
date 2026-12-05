#include "../src/audio_output.hpp"
#include <iostream>

int main() {
    anime::WasapiOutput output;
    // Do not require a physical device in CI; construction must be safe.
    std::cout << "native audio output: constructed\n";
    return 0;
}
