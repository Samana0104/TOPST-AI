#pragma once
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <deque>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

struct mosquitto;
struct mosquitto_message;

namespace KTopst
{
class TModel;

struct TMosquittoDeleter
{
    void operator()(mosquitto* client) const;
};

// libmosquitto 클라이언트 + 추론 루프. 설정의 모델을 모두 들고, 프레임마다 켜진 모델을 돌려 모델별 결과 토픽에 보낸다
// 영상 토픽마다 최신 메시지 하나만 보관해 카메라별 추론 기회를 유지한다
// (추론이 느리면 같은 토픽의 지난 프레임은 버린다: 실시간이라 쌓아 둘 이유가 없다)
// 연결·재연결은 libmosquitto 의 백그라운드 스레드가 한다. 브로커가 늦게 떠도 생성은 성공한다
class TMqttClient final
{
public:
    // TConfigManager 의 모델을 모두 NPU 에 올리고 브로커에 연결해 frame·mode 토픽을 구독한다
    TMqttClient();
    ~TMqttClient();
    TMqttClient(const TMqttClient&) = delete;
    TMqttClient& operator=(const TMqttClient&) = delete;

    // stopRequested 가 true 가 될 때까지 프레임 대기 -> 켜진 모델 추론 -> 결과 publish
    void Run(const std::atomic<bool>& stopRequested);

private:
    struct TModelSlot
    {
        std::unique_ptr<TModel> model;
        std::string resultTopic;
        int frames = 0;
        double inferTotalMs = 0.0;
    };

    // timeout 안에 새 메시지가 오면 payload 로 옮기고 true
    [[nodiscard]] bool WaitMessage(std::string& topicName, std::vector<uint8_t>& payload,
                                   std::chrono::milliseconds timeout);
    void InferFrame(const std::string& frameTopic, const std::vector<uint8_t>& jpg);
    void Report(double seconds);
    // D3-G 웹 토글에서 modelMode 모델이 frameTopic 카메라에 켜져 있는지
    [[nodiscard]] bool ModelEnabled(const std::string& modelMode, const std::string& frameTopic) const;
    // 연결이 끊겨 있으면 보내지 않고 false (실시간 결과라 쌓아 두지 않는다)
    bool Publish(const std::string& topicName, const std::string& payload);
    [[nodiscard]] bool IsConnected() const;

    static void OnConnect(mosquitto* client, void* self, int rc);
    static void OnDisconnect(mosquitto* client, void* self, int rc);
    static void OnMessage(mosquitto* client, void* self, const mosquitto_message* msg);

    std::vector<TModelSlot> models;
    std::string topic;
    std::string controlTopic;
    std::unique_ptr<mosquitto, TMosquittoDeleter> client;
    mutable std::mutex mutex;
    std::condition_variable messageArrived;
    std::map<std::string, std::vector<uint8_t>> pendingMessages;
    std::deque<std::string> pendingTopics;
    std::string controlMode = "both";
    std::map<std::string, std::string> cameraModes;
    bool connected = false;
    bool warnedTopicLimit = false;
};
} // namespace KTopst
