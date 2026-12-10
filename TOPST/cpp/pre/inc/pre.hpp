#pragma once
#include <opencv2/core.hpp>

#include "config.hpp"
#include "tensor.hpp"

// python/pre/pre.py 와 동일한 전처리
Tensor preprocess(const cv::Mat& bgr, const Config& cfg);
