#pragma once
#include <filesystem>
#include <string>
#include <vector>

namespace KTopst
{
// config.json 의 models 항목 하나 = 모델 하나 (json 키는 snake_case 그대로)
struct TConfig
{
    std::string board; // 결과 토픽 {board} 와 결과 JSON 의 board
    std::string mode;  // D3-G 토글에서 이 모델을 켜는 이름 ("construction", "fire"). 토글이 "both" 면 모두 켠다
    std::filesystem::path model; // NPU 모델 폴더 (입력 크기는 모델에서 읽는다)
    int npuCluster = 0;          // /dev/npu<n> (AI-G 는 0, 1). 모델마다 다르게 두면 동시에 추론한다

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

    // <root>/config.json 을 읽는다 (MQTT 설정 + models)
    void Load(const std::filesystem::path& root);
    [[nodiscard]] const std::vector<TConfig>& Models() const;
    [[nodiscard]] const TMqttConfig& Mqtt() const;

    TConfigManager(const TConfigManager&) = delete;
    TConfigManager& operator=(const TConfigManager&) = delete;

private:
    TConfigManager() = default;
    void RequireLoaded() const;

    std::vector<TConfig> modelConfigs;
    TMqttConfig mqttConfig;
    bool loaded = false;
};
} // namespace KTopst
