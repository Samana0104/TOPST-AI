#pragma once
#include <memory>

#include "TConfig.h"
#include "TTensor.h"

namespace cv
{
class Mat;
}

namespace KTopst
{
// AI-G NPU 추론 (Telechips libtcndnpu). npu_api.h 타입은 cpp 안(TImpl)에만 둔다
class TNpu final
{
public:
    // cfg.model 폴더(net.so, npu_cmd.bin, quantized_network.bin)를 /dev/npu<cluster> 에 올린다. 실패하면 std::runtime_error
    TNpu(const TConfig& cfg, int cluster);
    ~TNpu();
    // 장치·네트워크 핸들을 들고 있어서 복사하지 않는다
    TNpu(const TNpu&) = delete;
    TNpu& operator=(const TNpu&) = delete;

    // 모델의 네트워크 입력 크기
    [[nodiscard]] int InputWidth() const;
    [[nodiscard]] int InputHeight() const;
    // image = PrepareImage() 결과 (uint8 3채널, 네트워크 크기)
    // 결과 {N, 6} = x_min, y_min, x_max, y_max, score, class (네트워크 입력 픽셀 기준, class 는 0 부터)
    [[nodiscard]] TTensor Run(const cv::Mat& image);

private:
    struct TImpl;
    std::unique_ptr<TImpl> impl;
};
} // namespace KTopst
