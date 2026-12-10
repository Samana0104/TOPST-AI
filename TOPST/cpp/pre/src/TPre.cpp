#include "TPre.h"

#include <algorithm>
#include <cstddef>
#include <opencv2/imgproc.hpp>

namespace KTopst
{
namespace
{
constexpr int CHANNELS = 3;
}

TTensor Preprocess(const cv::Mat& bgr, const TConfig& cfg)
{
    const int width = cfg.inputWidth;
    const int height = cfg.inputHeight;
    cv::Mat img;

    if (cfg.letterbox)
    {
        const double r = std::min(static_cast<double>(width) / bgr.cols, static_cast<double>(height) / bgr.rows);
        // +0.5 후 버림: python/pre/pre.py 의 int(x + 0.5) 와 같은 반올림
        const int newW = static_cast<int>(bgr.cols * r + 0.5);
        const int newH = static_cast<int>(bgr.rows * r + 0.5);
        cv::Mat resized;
        cv::resize(bgr, resized, cv::Size(newW, newH), 0, 0, cv::INTER_LINEAR);
        const int left = (width - newW) / 2;
        const int top = (height - newH) / 2;
        cv::copyMakeBorder(resized, img, top, height - newH - top, left, width - newW - left,
                           cv::BORDER_CONSTANT, cv::Scalar::all(cfg.padValue));
    }
    else
    {
        cv::resize(bgr, img, cv::Size(width, height), 0, 0, cv::INTER_LINEAR);
    }

    if (cfg.color == "RGB")
    {
        cv::cvtColor(img, img, cv::COLOR_BGR2RGB);
    }

    const bool nchw = cfg.layout == "NCHW";
    const size_t plane = static_cast<size_t>(width) * height;
    TTensor t;
    t.data.resize(plane * CHANNELS);
    t.shape = nchw ? std::vector<int64_t>{1, CHANNELS, height, width}
                   : std::vector<int64_t>{1, height, width, CHANNELS};

    for (int y = 0; y < height; ++y)
    {
        const cv::Vec3b* row = img.ptr<cv::Vec3b>(y);
        for (int x = 0; x < width; ++x)
        {
            const size_t pixel = static_cast<size_t>(y) * width + x;
            for (int c = 0; c < CHANNELS; ++c)
            {
                const float v = (static_cast<float>(row[x][c]) * cfg.scale - cfg.mean[c]) / cfg.std[c];
                const size_t idx = nchw ? c * plane + pixel : pixel * CHANNELS + c;
                t.data[idx] = v;
            }
        }
    }
    return t;
}
} // namespace KTopst
