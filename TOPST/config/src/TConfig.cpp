#include "TConfig.h"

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

TConfig LoadModelConfig(const std::filesystem::path& root, const std::string& name)
{
    const std::filesystem::path path = root / (name + ".json");
    const nlohmann::json j = ReadJson(path);
    TConfig c;
    try
    {
        // 필수 값은 at() 으로 읽어서 빠지면 키 이름이 담긴 오류가 난다. 나머지는 없으면 TConfig 기본값
        c.board = j.at("board").get<std::string>();
        c.mode = j.at("mode").get<std::string>();
        c.backend = j.at("backend").get<std::string>();
        c.model = root / j.at("model").get<std::string>();
        c.npuCluster = j.value("npu_cluster", c.npuCluster);

        c.inputWidth = j.at("input_width").get<int>();
        c.inputHeight = j.at("input_height").get<int>();
        c.layout = j.value("layout", c.layout);
        c.color = j.value("color", c.color);
        c.letterbox = j.value("letterbox", 1) != 0; // json 에는 1 / 0 으로 적는다
        c.padValue = j.value("pad_value", c.padValue);
        c.scale = j.value("scale", c.scale);
        c.mean = j.value("mean", c.mean);
        c.std = j.value("std", c.std);
        c.labels = j.value("labels", c.labels);
        c.alertLabels = j.value("alert_labels", c.alertLabels);
    }
    catch (const nlohmann::json::exception& e)
    {
        throw std::runtime_error("config 오류 (" + path.string() + "): " + e.what());
    }
    // "both"·"off" 는 토글 값이라 모델 이름으로 쓰면 켜고 끄기가 어긋난다
    if (c.mode.empty() || c.mode == "both" || c.mode == "off")
    {
        throw std::runtime_error("config 오류 (" + path.string() + "): mode 는 both·off 가 아닌 이름이어야 함");
    }
    if (c.npuCluster != 0 && c.npuCluster != 1)
    {
        throw std::runtime_error("config 오류 (" + path.string() + "): npu_cluster 는 0 또는 1");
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
    std::vector<std::string> names;
    try
    {
        m.broker = j.at("broker").get<std::string>();
        m.port = j.at("port").get<int>();
        m.frameTopic = j.at("frame_topic").get<std::string>();
        m.resultTopic = j.at("result_topic").get<std::string>();
        m.modeTopic = j.at("mode_topic").get<std::string>();
        names = j.at("models").get<std::vector<std::string>>();
    }
    catch (const nlohmann::json::exception& e)
    {
        throw std::runtime_error("config 오류 (" + path.string() + "): " + e.what());
    }
    if (names.empty())
    {
        throw std::runtime_error("config 오류 (" + path.string() + "): models 가 비어 있음");
    }

    std::vector<TConfig> models;
    for (const std::string& name : names)
    {
        models.push_back(LoadModelConfig(root, name));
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
