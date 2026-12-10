#include "config.hpp"

#include <opencv2/core.hpp>
#include <stdexcept>

Config load_config(const std::filesystem::path& root, const std::string& board) {
    const auto path = root / "boards" / (board + ".json");
    cv::FileStorage fs(path.string(), cv::FileStorage::READ | cv::FileStorage::FORMAT_JSON);
    if (!fs.isOpened()) throw std::runtime_error("config 열기 실패: " + path.string());

    Config c;
    c.board = (std::string)fs["board"];
    c.backend = (std::string)fs["backend"];
    c.model = root / (std::string)fs["model"];
    if (!fs["num_threads"].empty()) c.num_threads = (int)fs["num_threads"];

    c.input_width = (int)fs["input_width"];
    c.input_height = (int)fs["input_height"];
    if (!fs["layout"].empty()) c.layout = (std::string)fs["layout"];
    if (!fs["color"].empty()) c.color = (std::string)fs["color"];
    if (!fs["letterbox"].empty()) c.letterbox = (int)fs["letterbox"] != 0;
    if (!fs["pad_value"].empty()) c.pad_value = (int)fs["pad_value"];
    if (!fs["scale"].empty()) c.scale = (float)(double)fs["scale"];
    for (int i = 0; i < 3; ++i) {
        if (!fs["mean"].empty()) c.mean[i] = (float)(double)fs["mean"][i];
        if (!fs["std"].empty()) c.std[i] = (float)(double)fs["std"][i];
    }
    return c;
}
