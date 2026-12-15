#include "TMqttClient.h"

#include <stdexcept>

#ifdef TOPST_WITH_MQTT
#include <mosquitto.h>

#include <iostream>

namespace KTopst
{
namespace
{
constexpr int KEEPALIVE_S = 30;
constexpr unsigned int RECONNECT_MIN_S = 1;
constexpr unsigned int RECONNECT_MAX_S = 10;
constexpr int QOS_AT_MOST_ONCE = 0;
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

bool TMqttClient::WaitMessage(std::vector<uint8_t>& payload, const std::chrono::milliseconds timeout)
{
    std::unique_lock<std::mutex> lock(mutex);
    if (!messageArrived.wait_for(lock, timeout, [this] { return hasNew; }))
    {
        return false;
    }
    payload.swap(latest);
    hasNew = false;
    return true;
}

bool TMqttClient::TakeControlUpdate(bool& enabled)
{
    std::scoped_lock lock(mutex);
    if (!hasControlUpdate)
    {
        return false;
    }
    enabled = controlEnabled;
    hasControlUpdate = false;
    return true;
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
    const int subRc = mosquitto_subscribe(client, nullptr, owner->topic.c_str(), QOS_AT_MOST_ONCE);
    if (subRc != MOSQ_ERR_SUCCESS)
    {
        std::cerr << "[mqtt] 구독 실패 " << owner->topic << " (" << mosquitto_strerror(subRc) << ")\n";
    }
    if (!owner->controlTopic.empty())
    {
        const int controlRc = mosquitto_subscribe(client, nullptr, owner->controlTopic.c_str(), QOS_AT_MOST_ONCE);
        if (controlRc != MOSQ_ERR_SUCCESS)
        {
            std::cerr << "[mqtt] 제어 토픽 구독 실패 " << owner->controlTopic << " ("
                      << mosquitto_strerror(controlRc) << ")\n";
        }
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
    if (!owner->controlTopic.empty() && msg->topic != nullptr && owner->controlTopic == msg->topic)
    {
        bool enabled = false;
        if (msg->payloadlen == 2 && std::string(reinterpret_cast<const char*>(data), 2) == "on")
        {
            enabled = true;
        }
        else if (msg->payloadlen != 3 || std::string(reinterpret_cast<const char*>(data), 3) != "off")
        {
            std::cerr << "[mqtt] 잘못된 화재 모드 메시지\n";
            return;
        }
        {
            std::scoped_lock lock(owner->mutex);
            owner->controlEnabled = enabled;
            owner->hasControlUpdate = true;
        }
        return;
    }
    {
        std::scoped_lock lock(owner->mutex);
        owner->latest.assign(data, data + msg->payloadlen);
        owner->hasNew = true;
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

bool TMqttClient::WaitMessage(std::vector<uint8_t>& /*payload*/, std::chrono::milliseconds /*timeout*/)
{
    return false;
}

bool TMqttClient::TakeControlUpdate(bool& /*enabled*/)
{
    return false;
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
