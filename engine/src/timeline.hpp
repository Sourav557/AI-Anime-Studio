#pragma once
#include <string>
#include <vector>
#include <optional>

namespace anime {

struct Clip {
    std::string id;
    int track = 0;
    double start = 0.0;
    double duration = 0.0;
    std::string source;
    double in_point = 0.0;
    std::string role = "video";
    std::string name;
    std::string text;
    int x = 0;
    int y = 0;
    float opacity = 1.0f;

    double end() const { return start + (duration > 0 ? duration : 0); }
};

class Timeline {
public:
    explicit Timeline(std::vector<Clip> clips = {}, double fps = 30.0);
    const std::vector<Clip>& clips() const { return clips_; }
    double duration() const;
    std::optional<Clip> find(const std::string& id) const;
    std::vector<Clip> range(double start, double end) const;
    bool replace(const Clip& clip);
    double fps() const { return fps_; }

private:
    std::vector<Clip> clips_;
    double fps_ = 30.0;
    void sort();
};

Timeline trim_clip(const Timeline& timeline, const std::string& id,
                   double in_point, double duration);
Timeline move_clip(const Timeline& timeline, const std::string& id,
                   int track, double start);
Timeline split_clip(const Timeline& timeline, const std::string& id,
                    double at);

}  // namespace anime
