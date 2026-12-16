#include "TMqttClient.h"

#include <stdexcept>

#ifdef TOPST_WITH_MQTT
#include <mosquitto.h>
#include <nlohmann/json.hpp>

#include <cstddef>
#include <iostream>
#include <utility>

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

bool ValidMode(const std::string& mode)
{
    return mode == "construction" || mode == "fire" || mode == "both" || mode == "off";
}
} // namespace

void TMosquittoDeleter::operator()(mosquitto* client) const
{
    mosquitto_destroy(client);
}

TMqttClient::TMqttClient(const std::string& host, const int port, const std::string& clientId,
                         const std::string& subscribeTopic, const std::string& controlTopicValue)
    : topic(subscribeTopic), controlTopic(controlTopicValue)
{
    mosquitto_lib_init();
    client.reset(mosquitto_new(clientId.c_str(), true, this));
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
    const int rc = mosquitto_connect_async(client.get(), host.c_str(), port, KEEPALIVE_S);
    if (rc != MOSQ_ERR_SUCCESS)
    {
        std::cerr << "[mqtt] " << host << ":" << port << " 연결 대기 (" << mosquitto_strerror(rc) << ")\n";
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

std::string TMqttClient::ModeFor(const std::string& frameTopic) const
{
    std::scoped_lock lock(mutex);
    const auto mode = cameraModes.find(frameTopic);
    return mode == cameraModes.end() ? controlMode : mode->second;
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

TMqttClient::TMqttClient(const std::string& /*host*/, int /*port*/, const std::string& /*clientId*/,
                         const std::string& /*subscribeTopic*/, const std::string& /*controlTopic*/)
{
    throw std::runtime_error("MQTT 미포함 빌드: AI-G 용은 make build-aig");
}

TMqttClient::~TMqttClient() = default;

bool TMqttClient::WaitMessage(std::string& /*topic*/, std::vector<uint8_t>& /*payload*/,
                              std::chrono::milliseconds /*timeout*/)
{
    return false;
}

std::string TMqttClient::ModeFor(const std::string& /*frameTopic*/) const
{
    return controlMode;
}

bool TMqttClient::Publish(const std::string& /*topicName*/, const std::string& /*payload*/)
{
    return false;
}

bool TMqttClient::IsConnected() const
{
    return false;
}
} // namespace KTopst

#endif
