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

// 1단계: 리사이즈(letterbox) + 색 순서. 네트워크 크기의 uint8 HWC 이미지 (NPU 는 이걸 바로 쓴다)
[[nodiscard]] cv::Mat PrepareImage(const cv::Mat& bgr, const TConfig& cfg);
// 2단계: scale / mean / std 정규화 + layout 에 맞춘 float 텐서
[[nodiscard]] TTensor ToTensor(const cv::Mat& image, const TConfig& cfg);

// python/pre/pre.py 와 동일한 전처리 (PrepareImage + ToTensor)
[[nodiscard]] TTensor Preprocess(const cv::Mat& bgr, const TConfig& cfg);
} // namespace KTopst
