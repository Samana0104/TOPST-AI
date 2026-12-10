// AI-G: NPU 추론 (Telechips libtcndnpu)
// 모델은 NPU 변환 결과 폴더: net.so, npu_cmd.bin, quantized_network.bin
// 입력: RGB HWC uint8 (board json 을 NHWC, scale 1 로 두면 pre 결과가 0~255 정수 float 이다)
// 출력: net.so 안의 후처리(NMS 포함) 결과. Tensor {N, 6} = x_min, y_min, x_max, y_max, score, class
//       좌표는 네트워크 입력(letterbox 된 이미지) 픽셀 기준
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <iterator>
#include <memory>
#include <stdexcept>
#include <string>

#include "backend.h"

#ifdef TOPST_WITH_NPU
extern "C" {
#include "npu_api.h"
}

namespace {

constexpr int NPU_CLUSTER = 0;          // AI-G 는 0, 1 두 클러스터
constexpr int RUN_TIMEOUT_MS = 1000;
constexpr int RGB24_WIDTH_ALIGN = 16;   // RGB24 입력은 가로가 16 의 배수여야 한다 (tc-nn-app 기준)
constexpr int CHANNELS = 3;
constexpr int DETECTION_FIELDS = 6;

struct NpuCloser
{
    void operator()(npu_t* p) const { npu_close(p); }
};
struct NetCloser
{
    void operator()(npu_net_t* p) const { network_close(p); }
};
struct BufCloser
{
    void operator()(npu_buf_t* p) const { buffer_close(p); }
};

class NpuBackend final : public Backend
{
public:
    explicit NpuBackend(const Config& cfg)
    {
        npu_.reset(npu_open(NPU_CLUSTER));
        if (!npu_)
        {
            throw std::runtime_error("npu_open 실패: /dev/npu" + std::to_string(NPU_CLUSTER));
        }

        const std::string dir = cfg.model.string();
        std::string so_file = dir + "/net.so";
        std::string cmd_file = dir + "/npu_cmd.bin";
        std::string param_file = dir + "/quantized_network.bin";
        net_.reset(network_load_from_file(npu_.get(), so_file.data(), cmd_file.data(), param_file.data()));
        if (!net_)
        {
            throw std::runtime_error("NPU 모델 로드 실패: " + dir);
        }

        width_ = network_get_input_width(net_.get());
        height_ = network_get_input_height(net_.get());
        if (width_ != cfg.input_width || height_ != cfg.input_height)
        {
            throw std::runtime_error("NPU 모델 입력 " + std::to_string(width_) + "x" + std::to_string(height_) +
                                     " 와 config 입력 크기가 다름");
        }
        if (width_ % RGB24_WIDTH_ALIGN != 0)
        {
            throw std::runtime_error("NPU RGB24 입력 가로는 16 의 배수여야 함");
        }
        if (network_get_type(net_.get()) != TELECHIPS_NPU_POST_DETECTOR)
        {
            throw std::runtime_error("detector 후처리 모델만 지원");
        }

        in_.reset(buffer_alloc(npu_.get(), CHANNELS * width_ * height_));
        out_.reset(buffer_alloc(npu_.get(), network_get_output_size(net_.get())));
        if (!in_ || !out_)
        {
            throw std::runtime_error("NPU 버퍼 할당 실패");
        }
    }

    NpuBackend(const NpuBackend&) = delete;
    NpuBackend& operator=(const NpuBackend&) = delete;

    std::vector<Tensor> run(const Tensor& input) override
    {
        const std::vector<int64_t> expected{1, height_, width_, CHANNELS};
        if (input.shape != expected)
        {
            throw std::runtime_error("NPU 입력은 NHWC {1, H, W, 3} 이어야 함 (board json layout)");
        }

        auto* dst = reinterpret_cast<uint8_t*>(buffer_get_addr(in_.get()));
        for (size_t i = 0; i < input.data.size(); ++i)
        {
            const float v = std::clamp(input.data[i], 0.0f, 255.0f);
            dst[i] = static_cast<uint8_t>(std::lround(v));
        }

        npu_err_bits_t status{};
        npu_perf_t perf{};
        if (network_run(net_.get(), in_.get(), out_.get(), &status, NPU_RUN_SYNC, &perf, RUN_TIMEOUT_MS) < 0)
        {
            throw std::runtime_error("NPU 추론 실패");
        }

        // enlight_objs_t 는 256 개 고정 배열이라 커서 멤버로 둔다
        objs_.cnt = 0;
        network_run_postprocess(net_.get(), out_.get(), &objs_);

        const int count = std::clamp(objs_.cnt, 0, static_cast<int>(std::size(objs_.obj)));
        Tensor det;
        det.shape = {count, DETECTION_FIELDS};
        det.data.reserve(static_cast<size_t>(count) * DETECTION_FIELDS);
        for (int i = 0; i < count; ++i)
        {
            const enlight_obj_t& o = objs_.obj[i];
            det.data.insert(det.data.end(), {o.x_min, o.y_min, o.x_max, o.y_max, o.score, static_cast<float>(o.cls)});
        }
        return {det};
    }

private:
    // 선언 순서 = 생성 순서, 소멸은 역순 (버퍼 -> 네트워크 -> 장치)
    std::unique_ptr<npu_t, NpuCloser> npu_;
    std::unique_ptr<npu_net_t, NetCloser> net_;
    std::unique_ptr<npu_buf_t, BufCloser> in_;
    std::unique_ptr<npu_buf_t, BufCloser> out_;
    int width_ = 0;
    int height_ = 0;
    enlight_objs_t objs_{};
};

}  // namespace

std::unique_ptr<Backend> make_npu_backend(const Config& cfg)
{
    return std::make_unique<NpuBackend>(cfg);
}

#else

// AI-G 용 빌드(make build-aig) 가 아니면 NPU 가 없다
std::unique_ptr<Backend> make_npu_backend(const Config& /*cfg*/)
{
    throw std::runtime_error("NPU 미포함 빌드: AI-G 용은 make build-aig");
}

#endif
