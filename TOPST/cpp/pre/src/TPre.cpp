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

TLetterbox ComputeLetterbox(const int cols, const int rows, const TConfig& cfg)
{
    const int width = cfg.inputWidth;
    const int height = cfg.inputHeight;
    TLetterbox lb;
    if (!cfg.letterbox)
    {
        lb.ratioX = static_cast<double>(width) / cols;
        lb.ratioY = static_cast<double>(height) / rows;
        lb.newWidth = width;
        lb.newHeight = height;
        return lb;
    }
    const double r = std::min(static_cast<double>(width) / cols, static_cast<double>(height) / rows);
    lb.ratioX = r;
    lb.ratioY = r;
    // +0.5 후 버림: python/pre/pre.py 의 int(x + 0.5) 와 같은 반올림
    lb.newWidth = static_cast<int>(cols * r + 0.5);
    lb.newHeight = static_cast<int>(rows * r + 0.5);
    lb.left = (width - lb.newWidth) / 2;
    lb.top = (height - lb.newHeight) / 2;
    return lb;
}

cv::Mat PrepareImage(const cv::Mat& bgr, const TConfig& cfg)
{
    const int width = cfg.inputWidth;
    const int height = cfg.inputHeight;
    cv::Mat img;

    if (cfg.letterbox)
    {
        const TLetterbox lb = ComputeLetterbox(bgr.cols, bgr.rows, cfg);
        cv::Mat resized;
        cv::resize(bgr, resized, cv::Size(lb.newWidth, lb.newHeight), 0, 0, cv::INTER_LINEAR);
        cv::copyMakeBorder(resized, img, lb.top, height - lb.newHeight - lb.top, lb.left, width - lb.newWidth - lb.left,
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
    return img;
}

TTensor ToTensor(const cv::Mat& img, const TConfig& cfg)
{
    const int width = cfg.inputWidth;
    const int height = cfg.inputHeight;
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

TTensor Preprocess(const cv::Mat& bgr, const TConfig& cfg)
{
    return ToTensor(PrepareImage(bgr, cfg), cfg);
}
} // namespace KTopst
