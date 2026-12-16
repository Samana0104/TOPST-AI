// AI-G: NPU 추론 (Telechips libtcndnpu)
// 모델은 NPU 변환 결과 폴더: net.so, npu_cmd.bin, quantized_network.bin
// 입력: RGB HWC uint8 (board json 을 NHWC, scale 1 로 두면 pre 결과가 0~255 정수 float 이다)
// 출력: net.so 안의 후처리(NMS 포함) 결과. TTensor {N, 6} = x_min, y_min, x_max, y_max, score, class
//       class 는 학습 데이터(data.yaml)와 같은 0 부터 번호로 바꿔 둔다
//       좌표는 네트워크 입력(letterbox 된 이미지) 픽셀 기준
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iterator>
#include <memory>
#include <opencv2/core.hpp>
#include <stdexcept>
#include <string>

#include "TBackend.h"

#ifdef TOPST_WITH_NPU
// C 헤더라 extern "C" 로 감싸고, 네임스페이스 밖(전역)에 둔다
extern "C"
{
#include "npu_api.h"
}

namespace KTopst
{
namespace
{
constexpr int NPU_CLUSTER = 0; // AI-G 는 0, 1 두 클러스터
constexpr int RUN_TIMEOUT_MS = 1000;
constexpr int RGB24_WIDTH_ALIGN = 16; // RGB24 입력은 가로가 16 의 배수여야 한다 (tc-nn-app 기준)
constexpr int CHANNELS = 3;
constexpr int DETECTION_FIELDS = 6;
constexpr int NPU_CLASS_BASE = 1; // net.so 후처리의 클래스 번호는 1 부터 시작한다

struct TNpuCloser
{
    void operator()(npu_t* p) const
    {
        npu_close(p);
    }
};

struct TNetCloser
{
    void operator()(npu_net_t* p) const
    {
        network_close(p);
    }
};

struct TBufCloser
{
    void operator()(npu_buf_t* p) const
    {
        buffer_close(p);
    }
};

class TNpuBackend final : public TBackend
{
public:
    explicit TNpuBackend(const TConfig& cfg)
    {
        npu.reset(npu_open(NPU_CLUSTER));
        if (!npu)
        {
            throw std::runtime_error("npu_open 실패: /dev/npu" + std::to_string(NPU_CLUSTER));
        }

        const std::string dir = cfg.model.string();
        std::string soFile = dir + "/net.so";
        std::string cmdFile = dir + "/npu_cmd.bin";
        std::string paramFile = dir + "/quantized_network.bin";
        net.reset(network_load_from_file(npu.get(), soFile.data(), cmdFile.data(), paramFile.data()));
        if (!net)
        {
            throw std::runtime_error("NPU 모델 로드 실패: " + dir);
        }

        width = network_get_input_width(net.get());
        height = network_get_input_height(net.get());
        if (width != cfg.inputWidth || height != cfg.inputHeight)
        {
            throw std::runtime_error("NPU 모델 입력 " + std::to_string(width) + "x" + std::to_string(height) +
                                     " 와 config 입력 크기가 다름");
        }
        if (width % RGB24_WIDTH_ALIGN != 0)
        {
            throw std::runtime_error("NPU RGB24 입력 가로는 16 의 배수여야 함");
        }
        if (network_get_type(net.get()) != TELECHIPS_NPU_POST_DETECTOR)
        {
            throw std::runtime_error("detector 후처리 모델만 지원");
        }
        // NPU 는 0~255 그대로 받는다. 정규화가 있으면 RunImage 가 건너뛰는 변환과 결과가 달라진다
        const bool identity = cfg.scale == 1.f && cfg.mean == std::array<float, 3>{0.f, 0.f, 0.f} &&
                              cfg.std == std::array<float, 3>{1.f, 1.f, 1.f};
        if (cfg.layout != "NHWC" || !identity)
        {
            throw std::runtime_error("NPU 는 board json 을 layout NHWC, scale 1, mean 0, std 1 로 둔다");
        }

        inBuf.reset(buffer_alloc(npu.get(), CHANNELS * width * height));
        outBuf.reset(buffer_alloc(npu.get(), network_get_output_size(net.get())));
        if (!inBuf || !outBuf)
        {
            throw std::runtime_error("NPU 버퍼 할당 실패");
        }
    }

    std::vector<TTensor> Run(const TTensor& input) override
    {
        const std::vector<int64_t> expected{1, height, width, CHANNELS};
        if (input.shape != expected)
        {
            throw std::runtime_error("NPU 입력은 NHWC {1, H, W, 3} 이어야 함 (board json layout)");
        }

        uint8_t* dst = reinterpret_cast<uint8_t*>(buffer_get_addr(inBuf.get()));
        for (size_t i = 0; i < input.data.size(); ++i)
        {
            const float v = std::clamp(input.data[i], 0.0f, 255.0f);
            dst[i] = static_cast<uint8_t>(std::lround(v));
        }
        return Infer();
    }

    std::vector<TTensor> RunImage(const cv::Mat& image, const TConfig& /*cfg*/) override
    {
        if (image.cols != width || image.rows != height || image.type() != CV_8UC3)
        {
            throw std::runtime_error("NPU 입력 이미지는 PrepareImage 결과 (uint8 3채널, 네트워크 크기) 여야 함");
        }
        uint8_t* dst = reinterpret_cast<uint8_t*>(buffer_get_addr(inBuf.get()));
        const size_t rowBytes = static_cast<size_t>(width) * CHANNELS;
        for (int y = 0; y < height; ++y)
        {
            std::memcpy(dst + y * rowBytes, image.ptr<uint8_t>(y), rowBytes);
        }
        return Infer();
    }

private:
    // 입력 버퍼가 채워진 상태에서 추론 + net.so 후처리
    std::vector<TTensor> Infer()
    {
        npu_err_bits_t status{};
        npu_perf_t perf{};
        if (network_run(net.get(), inBuf.get(), outBuf.get(), &status, NPU_RUN_SYNC, &perf, RUN_TIMEOUT_MS) < 0)
        {
            throw std::runtime_error("NPU 추론 실패");
        }

        // enlight_objs_t 는 256 개 고정 배열이라 커서 멤버로 둔다
        objs.cnt = 0;
        network_run_postprocess(net.get(), outBuf.get(), &objs);

        const int count = std::clamp(objs.cnt, 0, static_cast<int>(std::size(objs.obj)));
        TTensor det;
        det.shape = {count, DETECTION_FIELDS};
        det.data.reserve(static_cast<size_t>(count) * DETECTION_FIELDS);
        for (int i = 0; i < count; ++i)
        {
            const enlight_obj_t& o = objs.obj[i];
            det.data.insert(det.data.end(), {o.x_min, o.y_min, o.x_max, o.y_max, o.score, static_cast<float>(o.cls - NPU_CLASS_BASE)});
        }
        return {det};
    }

    // 선언 순서 = 생성 순서, 소멸은 역순 (버퍼 -> 네트워크 -> 장치)
    std::unique_ptr<npu_t, TNpuCloser> npu;
    std::unique_ptr<npu_net_t, TNetCloser> net;
    std::unique_ptr<npu_buf_t, TBufCloser> inBuf;
    std::unique_ptr<npu_buf_t, TBufCloser> outBuf;
    int width = 0;
    int height = 0;
    enlight_objs_t objs{};
};
} // namespace

std::unique_ptr<TBackend> MakeNpuBackend(const TConfig& cfg)
{
    return std::make_unique<TNpuBackend>(cfg);
}
} // namespace KTopst

#else

namespace KTopst
{
// AI-G 용 빌드(make build-aig) 가 아니면 NPU 가 없다
std::unique_ptr<TBackend> MakeNpuBackend(const TConfig& /*cfg*/)
{
    throw std::runtime_error("NPU 미포함 빌드: AI-G 용은 make build-aig");
}
} // namespace KTopst

#endif
