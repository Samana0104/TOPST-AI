#pragma once
#include <opencv2/core.hpp>

#include "TConfig.h"
#include "TTensor.h"

namespace KTopst
{
// python/pre/pre.py 와 동일한 전처리
[[nodiscard]] TTensor Preprocess(const cv::Mat& bgr, const TConfig& cfg);
} // namespace KTopst
