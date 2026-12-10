#pragma once
#include <memory>
#include <vector>

#include "TConfig.h"
#include "TTensor.h"

namespace cv
{
class Mat;
}

namespace KTopst
{
class TBackend
{
public:
    TBackend() = default;
    virtual ~TBackend() = default;
    // 장치·세션 핸들을 들고 있어서 복사하지 않는다
    TBackend(const TBackend&) = delete;
    TBackend& operator=(const TBackend&) = delete;

    [[nodiscard]] virtual std::vector<TTensor> Run(const TTensor& input) = 0;
    // image = PrepareImage() 결과 (uint8). 기본은 ToTensor 후 Run, NPU 는 uint8 을 그대로 넣어 변환을 건너뛴다
    [[nodiscard]] virtual std::vector<TTensor> RunImage(const cv::Mat& image, const TConfig& cfg);
};

// backend: "cpu" -> onnxruntime (D3-G), "npu" -> NPU (AI-G)
[[nodiscard]] std::unique_ptr<TBackend> CreateBackend(const TConfig& cfg);

[[nodiscard]] std::unique_ptr<TBackend> MakeCpuBackend(const TConfig& cfg);
[[nodiscard]] std::unique_ptr<TBackend> MakeNpuBackend(const TConfig& cfg);
} // namespace KTopst
