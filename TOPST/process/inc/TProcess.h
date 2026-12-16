#pragma once
#include <opencv2/core.hpp>

namespace KTopst
{
// 원본 -> 네트워크 입력 letterbox 변환. 박스를 원본 좌표로 되돌릴 때도 쓴다: 원본 x = (x - left) / ratio
struct TLetterbox
{
    double ratio = 1.0;
    int left = 0;
    int top = 0;
    int newWidth = 0;
    int newHeight = 0;
};

// width·height = 네트워크 입력 크기
[[nodiscard]] TLetterbox ComputeLetterbox(int cols, int rows, int width, int height);

// letterbox(회색 114 여백) + BGR -> RGB. 네트워크 크기의 uint8 HWC 이미지 (TNpu 가 그대로 쓴다)
// 학습(ultralytics YOLO) 전처리와 같다
[[nodiscard]] cv::Mat PrepareImage(const cv::Mat& bgr, int width, int height);
} // namespace KTopst
