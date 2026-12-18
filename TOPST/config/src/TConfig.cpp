#include "TConfig.h"

#include <cmath>
#include <fstream>
#include <nlohmann/json.hpp>
#include <stdexcept>

namespace KTopst
{
namespace
{
nlohmann::json ReadJson(const std::filesystem::path& path)
{
    std::ifstream file(path);
    if (!file)
    {
        throw std::runtime_error("config 열기 실패: " + path.string());
    }
    nlohmann::json j;
    try
    {
        j = nlohmann::json::parse(file);
    }
    catch (const nlohmann::json::exception& e)
    {
        throw std::runtime_error("config 오류 (" + path.string() + "): " + e.what());
    }
    return j;
}

// where = 오류 메시지에 쓸 위치 (config.json models[i])
TConfig LoadModelConfig(const nlohmann::json& j, const std::filesystem::path& root, const std::string& where)
{
    TConfig c;
    try
    {
        c.name = j.at("name").get<std::string>();
        c.mode = j.at("mode").get<std::string>();
        c.model = root / j.at("model").get<std::string>();
        c.confidenceThreshold = j.value("confidence_threshold", c.confidenceThreshold);
        c.labels = j.at("labels").get<std::vector<std::string>>();
        c.alertLabels = j.value("alert_labels", c.alertLabels);
    }
    catch (const nlohmann::json::exception& e)
    {
        throw std::runtime_error("config 오류 (" + where + "): " + e.what());
    }
    // "both"·"off" 는 토글 값이라 모델 이름으로 쓰면 켜고 끄기가 어긋난다
    if (c.mode.empty() || c.mode == "both" || c.mode == "off")
    {
        throw std::runtime_error("config 오류 (" + where + "): mode 는 both·off 가 아닌 이름이어야 함");
    }
    if (!std::isfinite(c.confidenceThreshold) || c.confidenceThreshold < 0.0 || c.confidenceThreshold > 1.0)
    {
        throw std::runtime_error("config 오류 (" + where + "): confidence_threshold 는 0~1 이어야 함");
    }
    return c;
}
} // namespace

TConfigManager& TConfigManager::Instance()
{
    static TConfigManager instance;
    return instance;
}

void TConfigManager::Load(const std::filesystem::path& root)
{
    const std::filesystem::path path = root / "config.json";
    const nlohmann::json j = ReadJson(path);
    TMqttConfig m;
    nlohmann::json modelItems;
    try
    {
        m.broker = j.at("broker").get<std::string>();
        m.port = j.at("port").get<int>();
        m.frameTopic = j.at("frame_topic").get<std::string>();
        m.resultTopic = j.at("result_topic").get<std::string>();
        m.modeTopic = j.at("mode_topic").get<std::string>();
        modelItems = j.at("models");
    }
    catch (const nlohmann::json::exception& e)
    {
        throw std::runtime_error("config 오류 (" + path.string() + "): " + e.what());
    }
    if (!modelItems.is_array() || modelItems.empty())
    {
        throw std::runtime_error("config 오류 (" + path.string() + "): models 는 비어 있지 않은 배열이어야 함");
    }

    std::vector<TConfig> models;
    for (size_t i = 0; i < modelItems.size(); ++i)
    {
        const std::string where = path.string() + " models[" + std::to_string(i) + "]";
        TConfig model = LoadModelConfig(modelItems[i], root, where);
        // name 이 같으면 결과 토픽이 겹친다
        for (const TConfig& other : models)
        {
            if (other.name == model.name)
            {
                throw std::runtime_error("config 오류 (" + where + "): name 이 겹침: " + model.name);
            }
        }
        models.push_back(model);
    }
    mqttConfig = m;
    modelConfigs = models;
    loaded = true;
}

const std::vector<TConfig>& TConfigManager::Models() const
{
    RequireLoaded();
    return modelConfigs;
}

const TMqttConfig& TConfigManager::Mqtt() const
{
    RequireLoaded();
    return mqttConfig;
}

void TConfigManager::RequireLoaded() const
{
    if (!loaded)
    {
        throw std::runtime_error("TConfigManager::Load 전에 설정을 읽음");
    }
}
} // namespace KTopst
