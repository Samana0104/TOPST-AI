#pragma once
#include <array>
#include <filesystem>
#include <string>

namespace KTopst
{
// boards/<board>.json. python/config/config.py 와 같은 키 (json 키는 snake_case 그대로)
struct TConfig
{
    std::string board;
    std::string backend; // "cpu" | "npu"
    std::filesystem::path model;
    int numThreads = 1;

    int inputWidth = 0;
    int inputHeight = 0;
    std::string layout = "NCHW"; // "NCHW" | "NHWC"
    std::string color = "RGB";   // "RGB" | "BGR"
    bool letterbox = true;
    int padValue = 114;
    float scale = 1.f;
    std::array<float, 3> mean{0.f, 0.f, 0.f};
    std::array<float, 3> std{1.f, 1.f, 1.f};
};

[[nodiscard]] TConfig LoadConfig(const std::filesystem::path& root, const std::string& board);
} // namespace KTopst
