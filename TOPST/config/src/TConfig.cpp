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
    try
    {
        return nlohmann::json::parse(file);
    }
    catch (const nlohmann::json::exception& e)
    {
        throw std::runtime_error("config 오류 (" + path.string() + "): " + e.what());
    }
}
} // namespace

TConfig LoadConfig(const std::filesystem::path& root, const std::string& board)
{
    const std::filesystem::path path = root / (board + ".json");
    const nlohmann::json j = ReadJson(path);
    TConfig c;
    try
    {
        // 필수 값은 at() 으로 읽어서 빠지면 키 이름이 담긴 오류가 난다. 나머지는 없으면 TConfig 기본값
        c.board = j.at("board").get<std::string>();
        c.backend = j.at("backend").get<std::string>();
        c.model = root / j.at("model").get<std::string>();
        c.numThreads = j.value("num_threads", c.numThreads);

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
    return c;
}

TServerConfig LoadServerConfig(const std::filesystem::path& root)
{
    const std::filesystem::path path = root / "server.json";
    const nlohmann::json j = ReadJson(path);
    TServerConfig s;
    try
    {
        s.broker = j.at("broker").get<std::string>();
        s.port = j.at("port").get<int>();
        s.frameTopic = j.at("frame_topic").get<std::string>();
        s.resultTopic = j.at("result_topic").get<std::string>();
        s.modeTopic = j.at("mode_topic").get<std::string>();
    }
    catch (const nlohmann::json::exception& e)
    {
        throw std::runtime_error("config 오류 (" + path.string() + "): " + e.what());
    }
    return s;
}
} // namespace KTopst
