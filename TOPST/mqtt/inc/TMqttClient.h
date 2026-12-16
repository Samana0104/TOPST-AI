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
class TInferPool;

struct TMosquittoDeleter
{
    void operator()(mosquitto* client) const;
};

// libmosquitto 클라이언트 + 추론. 받은 프레임을 한 번 디코딩해 켜진 모델마다 TInferPool 에 넘긴다.
// 결과는 추론 스레드가 모델별 결과 토픽에 보낸다
// 영상 토픽마다 최신 메시지 하나만 보관해 카메라별 추론 기회를 유지한다
// NPU 가 밀려 있으면 디코딩하지 않고 기다리므로, 지난 프레임은 JPEG 상태로 버려진다 (실시간이라 쌓아 둘 이유가 없다)
// 연결·재연결은 libmosquitto 의 백그라운드 스레드가 한다. 브로커가 늦게 떠도 생성은 성공한다
class TMqttClient final
{
public:
    // TConfigManager 의 모델을 모두 NPU 에 올리고 브로커에 연결해 frame·mode 토픽을 구독한다
    TMqttClient();
    ~TMqttClient();
    TMqttClient(const TMqttClient&) = delete;
    TMqttClient& operator=(const TMqttClient&) = delete;

    // stopRequested 가 true 가 될 때까지 프레임을 받아 추론에 넘긴다. 추론 스레드가 실패하면 예외
    void Run(const std::atomic<bool>& stopRequested);

private:
    // timeout 안에 새 메시지가 오면 payload 로 옮기고 true
    [[nodiscard]] bool WaitMessage(std::string& topicName, std::vector<uint8_t>& payload,
                                   std::chrono::milliseconds timeout);
    void DispatchFrame(const std::string& frameTopic, const std::vector<uint8_t>& jpg);
    void Report(double seconds);
    // D3-G 웹 토글에서 modelMode 모델이 frameTopic 카메라에 켜져 있는지
    [[nodiscard]] bool ModelEnabled(const std::string& modelMode, const std::string& frameTopic) const;
    // 추론 스레드에서도 부른다. 연결이 끊겨 있으면 보내지 않고 false (실시간 결과라 쌓아 두지 않는다)
    bool Publish(const std::string& topicName, const std::string& payload);
    [[nodiscard]] bool IsConnected() const;

    static void OnConnect(mosquitto* client, void* self, int rc);
    static void OnDisconnect(mosquitto* client, void* self, int rc);
    static void OnMessage(mosquitto* client, void* self, const mosquitto_message* msg);

    std::unique_ptr<TInferPool> pool;
    std::vector<std::string> resultTopics; // TConfigManager::Models() 순서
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
    int skippedFrames = 0; // 디코딩 전에 같은 카메라의 새 프레임으로 바뀐 수
};
} // namespace KTopst
