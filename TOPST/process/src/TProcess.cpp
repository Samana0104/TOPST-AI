#include "TProcess.h"

#include <algorithm>
#include <opencv2/imgproc.hpp>

namespace KTopst
{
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
    // +0.5 후 버림으로 반올림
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
} // namespace KTopst
