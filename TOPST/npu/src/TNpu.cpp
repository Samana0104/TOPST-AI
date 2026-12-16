// AI-G: NPU 추론 (Telechips libtcndnpu)
// 모델은 NPU 변환 결과 폴더: net.so, npu_cmd.bin, quantized_network.bin
// 입력: PrepareImage 결과 RGB HWC uint8 를 그대로 NPU 버퍼에 복사한다
// 출력: net.so 안의 후처리(NMS 포함) 결과. TTensor {N, 6} = x_min, y_min, x_max, y_max, score, class
//       class 는 학습 데이터(data.yaml)와 같은 0 부터 번호로 바꿔 둔다
//       좌표는 네트워크 입력(letterbox 된 이미지) 픽셀 기준
#include "TNpu.h"

#include <opencv2/core.hpp>
#include <stdexcept>

#ifdef TOPST_WITH_NPU
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <iterator>
#include <string>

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

} // namespace

struct TNpu::TImpl
{
    explicit TImpl(const TConfig& cfg)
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
        // NPU 는 0~255 uint8 을 그대로 받는다. 정규화 값이 있으면 학습 때 전처리와 달라진다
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

    TTensor Run(const cv::Mat& image)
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
        return det;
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

TNpu::TNpu(const TConfig& cfg) : impl(std::make_unique<TImpl>(cfg))
{
}

TTensor TNpu::Run(const cv::Mat& image)
{
    TTensor det = impl->Run(image);
    return det;
}
} // namespace KTopst

#else

namespace KTopst
{
// AI-G 용 빌드(make build-aig) 가 아니면 NPU 가 없다
struct TNpu::TImpl
{
};

TNpu::TNpu(const TConfig& /*cfg*/)
{
    throw std::runtime_error("NPU 미포함 빌드: AI-G 용은 make build-aig");
}

TTensor TNpu::Run(const cv::Mat& /*image*/)
{
    return TTensor{};
}
} // namespace KTopst

#endif

namespace KTopst
{
// TImpl 이 완전한 타입인 곳에서 정의해야 unique_ptr 가 지울 수 있다
TNpu::~TNpu() = default;
} // namespace KTopst
