#include "TConfig.h"

#include <opencv2/core.hpp>
#include <stdexcept>

namespace KTopst
{
namespace
{
std::vector<std::string> ReadStrings(const cv::FileNode& node)
{
    std::vector<std::string> values;
    for (const cv::FileNode item : node)
    {
        values.push_back(static_cast<std::string>(item));
    }
    return values;
}
} // namespace

TConfig LoadConfig(const std::filesystem::path& root, const std::string& board)
{
    const std::filesystem::path path = root / "boards" / (board + ".json");
    cv::FileStorage fs(path.string(), cv::FileStorage::READ | cv::FileStorage::FORMAT_JSON);
    if (!fs.isOpened())
    {
        throw std::runtime_error("config 열기 실패: " + path.string());
    }

    TConfig c;
    c.board = static_cast<std::string>(fs["board"]);
    c.backend = static_cast<std::string>(fs["backend"]);
    c.model = root / static_cast<std::string>(fs["model"]);
    if (!fs["num_threads"].empty())
    {
        c.numThreads = static_cast<int>(fs["num_threads"]);
    }

    c.inputWidth = static_cast<int>(fs["input_width"]);
    c.inputHeight = static_cast<int>(fs["input_height"]);
    if (!fs["layout"].empty())
    {
        c.layout = static_cast<std::string>(fs["layout"]);
    }
    if (!fs["color"].empty())
    {
        c.color = static_cast<std::string>(fs["color"]);
    }
    if (!fs["letterbox"].empty())
    {
        c.letterbox = static_cast<int>(fs["letterbox"]) != 0;
    }
    if (!fs["pad_value"].empty())
    {
        c.padValue = static_cast<int>(fs["pad_value"]);
    }
    if (!fs["scale"].empty())
    {
        c.scale = static_cast<float>(static_cast<double>(fs["scale"]));
    }
    for (size_t i = 0; i < c.mean.size(); ++i)
    {
        const int idx = static_cast<int>(i);
        if (!fs["mean"].empty())
        {
            c.mean[i] = static_cast<float>(static_cast<double>(fs["mean"][idx]));
        }
        if (!fs["std"].empty())
        {
            c.std[i] = static_cast<float>(static_cast<double>(fs["std"][idx]));
        }
    }
    c.labels = ReadStrings(fs["labels"]);
    c.alertLabels = ReadStrings(fs["alert_labels"]);
    return c;
}
} // namespace KTopst
