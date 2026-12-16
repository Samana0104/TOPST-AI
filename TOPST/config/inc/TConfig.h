#pragma once
#include <array>
#include <filesystem>
#include <string>
#include <vector>

namespace KTopst
{
// <root>/<board>.json (json 키는 snake_case 그대로)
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

struct TMqttConfig
{
    std::string broker;
    int port = 0;
    std::string frameTopic;  // 구독할 카메라 프레임 (+ = 모든 카메라)
    std::string resultTopic; // {board} 는 보드 이름으로 바뀐다. D3-G 는 topst/+/result 를 구독
    std::string modeTopic;   // D3-G 대시보드의 작업자·화재 토글
};

class TConfigManager final
{
public:
    [[nodiscard]] static TConfigManager& Instance();

    void Load(const std::filesystem::path& root, const std::string& board);
    [[nodiscard]] const TConfig& Board() const;
    [[nodiscard]] const TMqttConfig& Mqtt() const;

    TConfigManager(const TConfigManager&) = delete;
    TConfigManager& operator=(const TConfigManager&) = delete;

private:
    TConfigManager() = default;
    void RequireLoaded() const;

    TConfig boardConfig;
    TMqttConfig mqttConfig;
    bool loaded = false;
};
} // namespace KTopst
