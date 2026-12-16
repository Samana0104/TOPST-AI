#include "TProcess.h"

#include <algorithm>
#include <opencv2/imgproc.hpp>

namespace KTopst
{
namespace
{
constexpr int PAD_VALUE = 114; // ultralytics letterbox 여백 색
} // namespace

TLetterbox ComputeLetterbox(const int cols, const int rows, const int width, const int height)
{
    TLetterbox lb;
    lb.ratio = std::min(static_cast<double>(width) / cols, static_cast<double>(height) / rows);
    // +0.5 후 버림으로 반올림
    lb.newWidth = static_cast<int>(cols * lb.ratio + 0.5);
    lb.newHeight = static_cast<int>(rows * lb.ratio + 0.5);
    lb.left = (width - lb.newWidth) / 2;
    lb.top = (height - lb.newHeight) / 2;
    return lb;
}

cv::Mat PrepareImage(const cv::Mat& bgr, const int width, const int height)
{
    const TLetterbox lb = ComputeLetterbox(bgr.cols, bgr.rows, width, height);
    cv::Mat resized;
    cv::resize(bgr, resized, cv::Size(lb.newWidth, lb.newHeight), 0, 0, cv::INTER_LINEAR);
    cv::Mat img;
    cv::copyMakeBorder(resized, img, lb.top, height - lb.newHeight - lb.top, lb.left, width - lb.newWidth - lb.left,
                       cv::BORDER_CONSTANT, cv::Scalar::all(PAD_VALUE));
    cv::cvtColor(img, img, cv::COLOR_BGR2RGB);
    return img;
}
} // namespace KTopst
