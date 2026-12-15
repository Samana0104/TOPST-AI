#pragma once
#include <array>
#include <filesystem>
#include <string>
#include <vector>

namespace KTopst
{
// boards/<board>.json (json 키는 snake_case 그대로)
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

    // MQTT 결과에 실어 보내 D3-G 화면이 클래스 이름과 경고를 표시한다 (D3-G 에는 라벨 설정이 없다)
    std::vector<std::string> labels;      // 클래스 번호 순서 (data.yaml 과 같음)
    std::vector<std::string> alertLabels; // 경고로 표시할 라벨
};

[[nodiscard]] TConfig LoadConfig(const std::filesystem::path& root, const std::string& board);
} // namespace KTopst
