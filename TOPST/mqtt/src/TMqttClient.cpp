#include "TMqttClient.h"

#include <stdexcept>

#include "TConfig.h"
#include "TInferPool.h"

#ifdef TOPST_WITH_MQTT
#include <mosquitto.h>
#include <nlohmann/json.hpp>
#include <opencv2/core.hpp>
#include <opencv2/imgcodecs.hpp>

#include <algorithm>
#include <cstddef>
#include <iostream>
#include <sstream>
#include <utility>

#include "TTensor.h"

namespace KTopst
{
namespace
{
constexpr int KEEPALIVE_S = 30;
constexpr unsigned int RECONNECT_MIN_S = 1;
constexpr unsigned int RECONNECT_MAX_S = 10;
constexpr int QOS_AT_MOST_ONCE = 0;
constexpr int CONTROL_QOS = 1;
constexpr std::size_t MAX_PENDING_TOPICS = 16;
const std::string NAME_PLACEHOLDER = "{name}"; // config.json 의 result_topic 안에서 모델의 name 으로 바뀐다
const std::string CLIENT_ID = "topst-infer";
constexpr std::chrono::milliseconds FRAME_WAIT{500}; // 종료 신호를 이 간격으로 확인
constexpr std::chrono::seconds REPORT_INTERVAL{5};
constexpr float HELMET_REGION_BOTTOM = 0.35f;
constexpr float VEST_REGION_TOP = 0.25f;
constexpr float VEST_REGION_BOTTOM = 0.85f;

bool ValidMode(const std::string& mode)
{
    return mode == "construction" || mode == "fire" || mode == "both" || mode == "off";
}

double ElapsedMs(const std::chrono::steady_clock::time_point start)
{
    const std::chrono::duration<double, std::milli> elapsed = std::chrono::steady_clock::now() - start;
    return elapsed.count();
}

int FindLabelIndex(const TConfig& cfg, const std::string& label)
{
    const auto found = std::find(cfg.labels.begin(), cfg.labels.end(), label);
    return found == cfg.labels.end() ? -1 : static_cast<int>(found - cfg.labels.begin());
}

bool DetectionCenterInRegion(const float* person, const float* detection, const float top, const float bottom,
                             const float leftInset, const float rightInset)
{
    const float personWidth = person[2] - person[0];
    const float personHeight = person[3] - person[1];
    if (personWidth <= 0.f || personHeight <= 0.f)
    {
        return false;
    }

    const float centerX = (detection[0] + detection[2]) * 0.5f;
    const float centerY = (detection[1] + detection[3]) * 0.5f;
    return centerX >= person[0] + personWidth * leftInset
        && centerX <= person[2] - personWidth * rightInset
        && centerY >= person[1] + personHeight * top
        && centerY <= person[1] + personHeight * bottom;
}

bool HasDetectionInRegion(const TTensor& detections, const size_t count, const size_t personIndex,
                          const int classId, const float top, const float bottom,
                          const float leftInset, const float rightInset)
{
    if (classId < 0)
    {
        return false;
    }
    const float* person = &detections.data[personIndex * DETECTION_FIELDS];
    for (size_t i = 0; i < count; ++i)
    {
        if (i == personIndex)
        {
            continue;
        }
        const float* candidate = &detections.data[i * DETECTION_FIELDS];
        if (static_cast<int>(candidate[5]) == classId
            && DetectionCenterInRegion(person, candidate, top, bottom, leftInset, rightInset))
        {
            return true;
        }
    }
    return false;
}

nlohmann::json BuildDetections(const TConfig& cfg, const TTensor& det)
{
    nlohmann::json detections = nlohmann::json::array();
    const size_t count = det.data.size() / DETECTION_FIELDS;
    for (size_t i = 0; i < count; ++i)
    {
        const float* d = &det.data[i * DETECTION_FIELDS];
        detections.push_back({{"cls", static_cast<int>(d[5])}, {"score", d[4]}, {"box", {d[0], d[1], d[2], d[3]}}});
    }

    const int personId = FindLabelIndex(cfg, "person");
    const int helmetId = FindLabelIndex(cfg, "helmet");
    const int noHelmetId = FindLabelIndex(cfg, "no-helmet");
    const int vestId = FindLabelIndex(cfg, "vest");
    const int noVestId = FindLabelIndex(cfg, "no-vest");
    if (personId < 0)
    {
        return detections;
    }

    for (size_t i = 0; i < count; ++i)
    {
        const float* person = &det.data[i * DETECTION_FIELDS];
        if (static_cast<int>(person[5]) != personId || person[2] <= person[0] || person[3] <= person[1])
        {
            continue;
        }

        const bool helmetDetected = HasDetectionInRegion(
            det, count, i, helmetId, 0.f, HELMET_REGION_BOTTOM, 0.25f, 0.25f);
        const bool helmetViolationDetected = HasDetectionInRegion(
            det, count, i, noHelmetId, 0.f, 1.f, 0.f, 0.f);
        if (noHelmetId >= 0 && !helmetDetected && !helmetViolationDetected)
        {
            const float width = person[2] - person[0];
            const float height = person[3] - person[1];
            detections.push_back({
                {"cls", noHelmetId},
                {"score", person[4]},
                {"box", {person[0] + width * 0.25f, person[1], person[2] - width * 0.25f,
                         person[1] + height * HELMET_REGION_BOTTOM}},
            });
        }

        const bool vestDetected = HasDetectionInRegion(
            det, count, i, vestId, VEST_REGION_TOP, VEST_REGION_BOTTOM, 0.1f, 0.1f);
        const bool vestViolationDetected = HasDetectionInRegion(
            det, count, i, noVestId, 0.f, 1.f, 0.f, 0.f);
        if (noVestId >= 0 && !vestDetected && !vestViolationDetected)
        {
            const float width = person[2] - person[0];
            const float height = person[3] - person[1];
            detections.push_back({
                {"cls", noVestId},
                {"score", person[4]},
                {"box", {person[0] + width * 0.1f, person[1] + height * VEST_REGION_TOP,
                         person[2] - width * 0.1f, person[1] + height * VEST_REGION_BOTTOM}},
            });
        }
    }
    return detections;
}

// {"frame_topic":..,"labels":[..],"alert_labels":[..],"width":..,"height":..,"infer_ms":..,"detections":[...]}
// det 는 TInferPool 추론 결과 (박스는 원본 프레임 픽셀 기준)
std::string ResultJson(const TConfig& cfg, const std::string& frameTopic, const cv::Mat& img, const TTensor& det,
                       const double inferMs)
{
    const nlohmann::json detections = BuildDetections(cfg, det);
    const nlohmann::json result = {
        {"frame_topic", frameTopic},
        {"labels", cfg.labels},
        {"alert_labels", cfg.alertLabels},
        {"width", img.cols},
        {"height", img.rows},
        {"infer_ms", inferMs},
        {"detections", detections},
    };
    // NaN 은 null, 잘못된 UTF-8 은 대체 문자로 쓴다. 기본 설정은 예외를 던져 상주 루프가 멈춘다
    const std::string text = result.dump(-1, ' ', false, nlohmann::json::error_handler_t::replace);
    return text;
}
} // namespace

void TMosquittoDeleter::operator()(mosquitto* client) const
{
    mosquitto_destroy(client);
}

TMqttClient::TMqttClient()
{
    const TMqttConfig& cfg = TConfigManager::Instance().Mqtt();
    const std::vector<TConfig>& modelCfgs = TConfigManager::Instance().Models();
    if (modelCfgs.size() > 1 && cfg.resultTopic.find(NAME_PLACEHOLDER) == std::string::npos)
    {
        throw std::runtime_error("모델이 여럿이면 result_topic 에 " + NAME_PLACEHOLDER + " 이 있어야 함 (결과가 섞인다)");
    }
    for (const TConfig& modelCfg : modelCfgs)
    {
        std::string resultTopic = cfg.resultTopic;
        const size_t placeholder = resultTopic.find(NAME_PLACEHOLDER);
        if (placeholder != std::string::npos)
        {
            resultTopic.replace(placeholder, NAME_PLACEHOLDER.size(), modelCfg.name);
        }
        std::cerr << "[" << modelCfg.name << "] " << modelCfg.model.string() << " (" << modelCfg.mode << ") -> "
                  << resultTopic << "\n";
        resultTopics.push_back(resultTopic);
    }
    // NPU 로드가 실패하면 브로커에 붙기 전에 끝낸다
    TResultHandler onResult = [this, &modelCfgs](const std::size_t modelIndex, const std::string& frameTopic,
                                                 const cv::Mat& img, const TTensor& det, const double inferMs)
    {
        Publish(resultTopics[modelIndex], ResultJson(modelCfgs[modelIndex], frameTopic, img, det, inferMs));
    };
    pool = std::make_unique<TInferPool>(modelCfgs, std::move(onResult));
    topic = cfg.frameTopic;
    controlTopic = cfg.modeTopic;
    std::cerr << "[mqtt] " << cfg.broker << ":" << cfg.port << "  구독 " << topic << "  (제어: " << controlTopic
              << ")\n";
    mosquitto_lib_init();
    client.reset(mosquitto_new(CLIENT_ID.c_str(), true, this));
    if (!client)
    {
        mosquitto_lib_cleanup();
        throw std::runtime_error("mosquitto_new 실패");
    }
    mosquitto_connect_callback_set(client.get(), &TMqttClient::OnConnect);
    mosquitto_disconnect_callback_set(client.get(), &TMqttClient::OnDisconnect);
    mosquitto_message_callback_set(client.get(), &TMqttClient::OnMessage);
    mosquitto_reconnect_delay_set(client.get(), RECONNECT_MIN_S, RECONNECT_MAX_S, true);

    // 브로커가 아직 없어도 실패로 보지 않는다: 아래 백그라운드 스레드가 계속 재연결한다
    const int rc = mosquitto_connect_async(client.get(), cfg.broker.c_str(), cfg.port, KEEPALIVE_S);
    if (rc != MOSQ_ERR_SUCCESS)
    {
        std::cerr << "[mqtt] " << cfg.broker << ":" << cfg.port << " 연결 대기 (" << mosquitto_strerror(rc) << ")\n";
    }
    if (mosquitto_loop_start(client.get()) != MOSQ_ERR_SUCCESS)
    {
        client.reset();
        mosquitto_lib_cleanup();
        throw std::runtime_error("mosquitto_loop_start 실패");
    }
}

TMqttClient::~TMqttClient()
{
    // 추론 스레드가 Publish 로 client 를 쓰므로 먼저 멈춘다
    pool.reset();
    // disconnect 가 상태를 '끊는 중' 으로 바꿔야 재연결 중인 스레드도 끝난다
    mosquitto_disconnect(client.get());
    mosquitto_loop_stop(client.get(), false);
    client.reset();
    mosquitto_lib_cleanup();
}

bool TMqttClient::WaitMessage(std::string& topicName, std::vector<uint8_t>& payload,
                              const std::chrono::milliseconds timeout)
{
    std::unique_lock<std::mutex> lock(mutex);
    if (!messageArrived.wait_for(lock, timeout, [this] { return !pendingTopics.empty(); }))
    {
        return false;
    }
    topicName = std::move(pendingTopics.front());
    pendingTopics.pop_front();
    const auto message = pendingMessages.find(topicName);
    if (message == pendingMessages.end())
    {
        throw std::logic_error("MQTT 대기 메시지 상태가 일치하지 않음");
    }
    payload.swap(message->second);
    pendingMessages.erase(message);
    return true;
}

void TMqttClient::Run(const std::atomic<bool>& stopRequested)
{
    std::vector<uint8_t> jpg;
    std::string frameTopic;
    std::chrono::steady_clock::time_point lastReport = std::chrono::steady_clock::now();
    while (!stopRequested)
    {
        // NPU 가 밀려 있으면 디코딩하지 않는다. 그동안 들어온 프레임은 OnMessage 가 카메라마다 최신 것으로 바꿔 둔다
        if (pool->WaitForRoom(FRAME_WAIT) && WaitMessage(frameTopic, jpg, FRAME_WAIT))
        {
            DispatchFrame(frameTopic, jpg);
        }
        if (pool->Failed())
        {
            throw std::runtime_error("추론 실패로 종료");
        }
        if (std::chrono::steady_clock::now() - lastReport >= REPORT_INTERVAL)
        {
            Report(ElapsedMs(lastReport) / 1000.0);
            lastReport = std::chrono::steady_clock::now();
        }
    }
}

void TMqttClient::DispatchFrame(const std::string& frameTopic, const std::vector<uint8_t>& jpg)
{
    const std::vector<TConfig>& modelCfgs = TConfigManager::Instance().Models();
    std::vector<std::size_t> enabled;
    for (std::size_t i = 0; i < modelCfgs.size(); ++i)
    {
        if (ModelEnabled(modelCfgs[i].mode, frameTopic))
        {
            enabled.push_back(i);
        }
    }
    if (enabled.empty())
    {
        return;
    }
    // 한 번만 디코딩해 켜진 모델이 같이 읽는다 (읽기 전용이라 스레드 간 공유해도 된다)
    const std::shared_ptr<const cv::Mat> img = std::make_shared<const cv::Mat>(cv::imdecode(jpg, cv::IMREAD_COLOR));
    if (img->empty())
    {
        std::cerr << "warn: JPEG 디코딩 실패 (" << frameTopic << ", " << jpg.size() << " bytes)\n";
        return;
    }
    for (const std::size_t modelIndex : enabled)
    {
        pool->Submit(modelIndex, frameTopic, img);
    }
}

void TMqttClient::Report(const double seconds)
{
    std::ostringstream line;
    const std::vector<TConfig>& modelCfgs = TConfigManager::Instance().Models();
    const std::vector<TModelStats> allStats = pool->TakeStats();
    for (std::size_t i = 0; i < allStats.size(); ++i)
    {
        const TModelStats& stats = allStats[i];
        const double avgMs = stats.frames ? stats.inferTotalMs / stats.frames : 0.0;
        line << "[" << modelCfgs[i].name << "] " << stats.frames / seconds << " fps, infer " << avgMs
             << " ms, drop " << stats.dropped << "  ";
    }
    int skipped = 0;
    {
        std::scoped_lock lock(mutex);
        skipped = skippedFrames;
        skippedFrames = 0;
    }
    line << "skip " << skipped << "  mqtt " << (IsConnected() ? "연결됨" : "끊김");
    std::cerr << line.str() << "\n";
}

bool TMqttClient::ModelEnabled(const std::string& modelMode, const std::string& frameTopic) const
{
    std::string mode;
    {
        std::scoped_lock lock(mutex);
        const auto cameraMode = cameraModes.find(frameTopic);
        mode = cameraMode == cameraModes.end() ? controlMode : cameraMode->second;
    }
    return mode == modelMode || mode == "both";
}

bool TMqttClient::Publish(const std::string& topicName, const std::string& payload)
{
    if (!IsConnected())
    {
        return false;
    }
    const int rc = mosquitto_publish(client.get(), nullptr, topicName.c_str(), static_cast<int>(payload.size()),
                                     payload.data(), QOS_AT_MOST_ONCE, false);
    return rc == MOSQ_ERR_SUCCESS;
}

bool TMqttClient::IsConnected() const
{
    std::scoped_lock lock(mutex);
    return connected;
}

void TMqttClient::OnConnect(mosquitto* client, void* self, const int rc)
{
    TMqttClient* owner = static_cast<TMqttClient*>(self);
    std::cerr << "[mqtt] 연결 " << (rc == 0 ? "됨" : "실패: " + std::string(mosquitto_connack_string(rc))) << "\n";
    if (rc != 0)
    {
        return;
    }
    // 재연결 때도 다시 구독해야 한다 (clean session)
    // 첫 프레임보다 먼저 브로커에 저장된 카메라별 모드를 받는다.
    if (!owner->controlTopic.empty())
    {
        const int controlRc = mosquitto_subscribe(client, nullptr, owner->controlTopic.c_str(), CONTROL_QOS);
        if (controlRc != MOSQ_ERR_SUCCESS)
        {
            std::cerr << "[mqtt] 제어 토픽 구독 실패 " << owner->controlTopic << " ("
                      << mosquitto_strerror(controlRc) << ")\n";
        }
    }
    const int subRc = mosquitto_subscribe(client, nullptr, owner->topic.c_str(), QOS_AT_MOST_ONCE);
    if (subRc != MOSQ_ERR_SUCCESS)
    {
        std::cerr << "[mqtt] 구독 실패 " << owner->topic << " (" << mosquitto_strerror(subRc) << ")\n";
    }
    std::scoped_lock lock(owner->mutex);
    owner->connected = true;
}

void TMqttClient::OnDisconnect(mosquitto* /*client*/, void* self, const int rc)
{
    TMqttClient* owner = static_cast<TMqttClient*>(self);
    if (rc != 0)
    {
        std::cerr << "[mqtt] 연결 끊김, 재연결 중 (" << mosquitto_strerror(rc) << ")\n";
    }
    std::scoped_lock lock(owner->mutex);
    owner->connected = false;
}

void TMqttClient::OnMessage(mosquitto* /*client*/, void* self, const mosquitto_message* msg)
{
    TMqttClient* owner = static_cast<TMqttClient*>(self);
    const uint8_t* data = static_cast<const uint8_t*>(msg->payload);
    if (msg->payloadlen <= 0 || data == nullptr)
    {
        return;
    }
    if (!owner->controlTopic.empty() && msg->topic != nullptr && owner->controlTopic == msg->topic)
    {
        std::string mode(
            reinterpret_cast<const char*>(data), static_cast<std::size_t>(msg->payloadlen));
        std::map<std::string, std::string> modes;
        // 기존 단일 모드 문자열도 허용한다. 전체 설정이 유효할 때만 교체한다.
        if (!ValidMode(mode))
        {
            const nlohmann::json settings = nlohmann::json::parse(mode, nullptr, false);
            if (!settings.contains("default") || !settings.at("default").is_string()
                || !settings.contains("cameras") || !settings.at("cameras").is_object()
                || settings.at("cameras").size() > MAX_PENDING_TOPICS)
            {
                std::cerr << "[mqtt] 잘못된 추론 모드 메시지\n";
                return;
            }
            mode = settings.at("default").get<std::string>();
            if (!ValidMode(mode))
            {
                return;
            }
            for (const auto& [name, value] : settings.at("cameras").items())
            {
                if (name.empty() || !value.is_string() || !ValidMode(value.get_ref<const std::string&>()))
                {
                    return;
                }
                modes.emplace(name, value.get<std::string>());
            }
        }
        std::scoped_lock lock(owner->mutex);
        owner->controlMode = std::move(mode);
        owner->cameraModes = std::move(modes);
        return;
    }
    if (msg->topic == nullptr)
    {
        return;
    }
    {
        std::scoped_lock lock(owner->mutex);
        const std::string topicName = msg->topic;
        const auto message = owner->pendingMessages.find(topicName);
        if (message == owner->pendingMessages.end())
        {
            if (owner->pendingMessages.size() >= MAX_PENDING_TOPICS)
            {
                if (!owner->warnedTopicLimit)
                {
                    std::cerr << "[mqtt] 대기 중인 프레임 토픽이 너무 많아 새 토픽을 잠시 무시합니다\n";
                    owner->warnedTopicLimit = true;
                }
                return;
            }
            owner->pendingTopics.push_back(topicName);
            owner->pendingMessages.emplace(
                topicName, std::vector<uint8_t>(data, data + msg->payloadlen));
        }
        else
        {
            message->second.assign(data, data + msg->payloadlen);
            ++owner->skippedFrames;
        }
    }
    owner->messageArrived.notify_one();
}
} // namespace KTopst

#else

namespace KTopst
{
// AI-G 용 빌드(make build-aig) 가 아니면 MQTT 가 없다
void TMosquittoDeleter::operator()(mosquitto* /*client*/) const
{
}

TMqttClient::TMqttClient()
{
    throw std::runtime_error("MQTT 미포함 빌드: AI-G 용은 make build-aig");
}

TMqttClient::~TMqttClient() = default;

void TMqttClient::Run(const std::atomic<bool>& /*stopRequested*/)
{
}
} // namespace KTopst

#endif
