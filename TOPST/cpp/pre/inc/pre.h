#pragma once
#include <opencv2/core.hpp>

#include "config.h"
#include "tensor.h"

// python/pre/pre.py 와 동일한 전처리
[[nodiscard]] Tensor preprocess(const cv::Mat& bgr, const Config& cfg);
