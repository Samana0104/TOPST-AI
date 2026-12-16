#pragma once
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

namespace cv
{
class Mat;
}

namespace KTopst
{
struct TTensor;

struct TMosquittoDeleter
{
    void operator()(mosquitto* client) const;
};

// libmosquitto 클라이언트. 영상 토픽마다 최신 메시지 하나만 보관해 카메라별 추론 기회를 유지한다
// (추론이 느리면 같은 토픽의 지난 프레임은 버린다: 실시간이라 쌓아 둘 이유가 없다)
// 연결·재연결은 libmosquitto 의 백그라운드 스레드가 한다. 브로커가 늦게 떠도 생성은 성공한다
class TMqttClient final
{
public:
    // TConfigManager 의 설정으로 연결하고 frame·mode 토픽을 구독한다 (client id 는 topst-<board>)
    TMqttClient();
    ~TMqttClient();
    TMqttClient(const TMqttClient&) = delete;
    TMqttClient& operator=(const TMqttClient&) = delete;

    // timeout 안에 새 메시지가 오면 payload 로 옮기고 true
    [[nodiscard]] bool WaitMessage(std::string& topic, std::vector<uint8_t>& payload,
                                   std::chrono::milliseconds timeout);
    // D3-G 웹의 작업자·화재 토글에서 이 보드 모델이 frameTopic 카메라에 켜져 있는지
    [[nodiscard]] bool ModelEnabled(const std::string& frameTopic) const;
    // 검출 결과를 JSON 으로 결과 토픽에 보낸다. img = 원본 프레임, det = TNpu 결과
    // 연결이 끊겨 있으면 보내지 않고 false (실시간 결과라 쌓아 두지 않는다)
    bool PublishResult(const std::string& frameTopic, const cv::Mat& img, const TTensor& det, double inferMs);
    [[nodiscard]] bool IsConnected() const;

private:
    static void OnConnect(mosquitto* client, void* self, int rc);
    static void OnDisconnect(mosquitto* client, void* self, int rc);
    static void OnMessage(mosquitto* client, void* self, const mosquitto_message* msg);

    std::string topic;
    std::string controlTopic;
    std::string resultTopic;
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
