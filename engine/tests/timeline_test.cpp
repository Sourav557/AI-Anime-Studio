#include "../src/timeline.hpp"
#include <cassert>
#include <cmath>
#include <iostream>

using namespace anime;

static Timeline sample() {
    return Timeline({
        Clip{"a", 0, 0.0, 5.0, "a.mp4"},
        Clip{"b", 0, 5.0, 5.0, "b.mp4"},
        Clip{"n", 2, 0.0, 10.0, "", 0.0, "audio"},
    });
}

int main() {
    auto base = sample();
    assert(std::abs(base.duration() - 10.0) < 1e-9);
    assert(base.range(4.0, 6.0).size() == 3);

    auto trimmed = trim_clip(base, "a", 1.0, 3.0);
    assert(std::abs(trimmed.find("a")->in_point - 1.0) < 1e-9);
    assert(std::abs(trimmed.find("b")->duration - 5.0) < 1e-9);

    auto moved = move_clip(base, "a", 1, 2.0);
    assert(moved.find("a")->track == 1);
    assert(std::abs(moved.find("a")->start - 2.0) < 1e-9);

    auto split = split_clip(base, "b", 7.5);
    assert(std::abs(split.find("b")->duration - 2.5) < 1e-9);
    assert(std::abs(split.find("b_b")->start - 7.5) < 1e-9);

    std::cout << "native timeline tests: 5 passed\n";
    return 0;
}
