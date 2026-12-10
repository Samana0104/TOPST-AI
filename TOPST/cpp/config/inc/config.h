#pragma once
#include <array>
#include <filesystem>
#include <string>

// boards/<board>.json. python/config/config.py 와 같은 키.
struct Config
{
    std::string board;
    std::string backend;  // "cpu" | "npu"
    std::filesystem::path model;
    int num_threads = 1;

    int input_width = 0;
    int input_height = 0;
    std::string layout = "NCHW";  // "NCHW" | "NHWC"
    std::string color = "RGB";    // "RGB" | "BGR"
    bool letterbox = true;
    int pad_value = 114;
    float scale = 1.f;
    std::array<float, 3> mean{0.f, 0.f, 0.f};
    std::array<float, 3> std{1.f, 1.f, 1.f};
};

[[nodiscard]] Config load_config(const std::filesystem::path& root, const std::string& board);
