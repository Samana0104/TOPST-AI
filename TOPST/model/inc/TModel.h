#pragma once
#include "TConfig.h"
#include "TNpu.h"
#include "TTensor.h"

namespace cv
{
class Mat;
}

namespace KTopst
{
// 모델 하나: 설정 + NPU. config.json 의 models 마다 하나씩 만든다
class TModel final
{
public:
    explicit TModel(const TConfig& cfg);
    TModel(const TModel&) = delete;
    TModel& operator=(const TModel&) = delete;

    [[nodiscard]] const TConfig& Config() const;
    // bgr = 원본 프레임. 결과 {N, 6} = x1, y1, x2, y2, score, class (박스는 원본 픽셀 기준)
    [[nodiscard]] TTensor Run(const cv::Mat& bgr);

private:
    TConfig config;
    TNpu npu;
};
} // namespace KTopst
