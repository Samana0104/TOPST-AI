#pragma once
#include <filesystem>
#include <string>
#include <vector>

namespace KTopst
{
// config.json 의 models 항목 하나 = 모델 하나 (json 키는 snake_case 그대로)
struct TConfig
{
    std::string name;  // 결과 토픽의 {name} 자리에 들어간다 (D3-G 는 토픽으로 모델을 구분한다)
    std::string mode;  // D3-G 토글에서 이 모델을 켜는 이름 ("construction", "fire"). 토글이 "both" 면 모두 켠다
    std::filesystem::path model; // NPU 모델 폴더 (입력 크기는 모델에서 읽는다). NPU 클러스터마다 모두 올린다
    double confidenceThreshold = 0.5; // config.json 에 값이 없을 때 쓰는 결과 발행 기준

    // MQTT 결과에 실어 보내 D3-G 화면이 클래스 이름과 경고를 표시한다 (D3-G 에는 라벨 설정이 없다)
    std::vector<std::string> labels;      // 클래스 번호 순서 (data.yaml 과 같음)
    std::vector<std::string> alertLabels; // 경고로 표시할 라벨
};

struct TMqttConfig
{
    std::string broker;
    int port = 0;
    std::string frameTopic;  // 구독할 카메라 프레임 (+ = 모든 카메라)
    std::string resultTopic; // {name} 은 모델 name 으로 바뀐다. D3-G 는 topst/+/result 를 구독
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
