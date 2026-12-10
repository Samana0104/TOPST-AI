#pragma once
#include <opencv2/core.hpp>

#include "TConfig.h"
#include "TTensor.h"

namespace KTopst
{
// 원본 -> 네트워크 입력 변환. 박스를 원본 좌표로 되돌릴 때도 쓴다: 원본 x = (x - left) / ratioX
struct TLetterbox
{
    double ratioX = 1.0;
    double ratioY = 1.0;
    int left = 0;
    int top = 0;
    int newWidth = 0;
    int newHeight = 0;
};

[[nodiscard]] TLetterbox ComputeLetterbox(int cols, int rows, const TConfig& cfg);

// python/pre/pre.py 와 동일한 전처리
[[nodiscard]] TTensor Preprocess(const cv::Mat& bgr, const TConfig& cfg);
} // namespace KTopst
