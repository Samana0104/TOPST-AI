#include "TModel.h"

#include <algorithm>
#include <cstddef>
#include <opencv2/core.hpp>

#include "TProcess.h"

namespace KTopst
{
TModel::TModel(const TConfig& cfg) : config(cfg), npu(cfg)
{
}

const TConfig& TModel::Config() const
{
    return config;
}

TTensor TModel::Run(const cv::Mat& bgr)
{
    const cv::Mat input = PrepareImage(bgr, config);
    TTensor det = npu.Run(input);

    // NPU 박스는 letterbox 된 네트워크 입력 기준이라 원본 좌표로 되돌린다
    const TLetterbox lb = ComputeLetterbox(bgr.cols, bgr.rows, config);
    const float width = static_cast<float>(bgr.cols);
    const float height = static_cast<float>(bgr.rows);
    const size_t count = det.data.size() / DETECTION_FIELDS;
    for (size_t i = 0; i < count; ++i)
    {
        float* d = &det.data[i * DETECTION_FIELDS];
        d[0] = std::clamp(static_cast<float>((d[0] - lb.left) / lb.ratioX), 0.f, width);
        d[1] = std::clamp(static_cast<float>((d[1] - lb.top) / lb.ratioY), 0.f, height);
        d[2] = std::clamp(static_cast<float>((d[2] - lb.left) / lb.ratioX), 0.f, width);
        d[3] = std::clamp(static_cast<float>((d[3] - lb.top) / lb.ratioY), 0.f, height);
    }
    return det;
}
} // namespace KTopst
