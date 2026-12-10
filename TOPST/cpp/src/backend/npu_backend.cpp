// AI-G: NPU 추론. SDK 확인 후 채울 것.
#include <stdexcept>

#include "backend/backend.hpp"

namespace {

class NpuBackend : public Backend {
public:
    explicit NpuBackend(const Config& /*cfg*/) {
        // TODO: NPU SDK 초기화 + cfg.model 로드
        //       SDK 헤더/라이브러리는 CMakeLists.txt 의 TOPST_WITH_NPU 부분에 연결
        throw std::runtime_error("NPU backend 미구현: AI-G NPU SDK 연동 필요");
    }

    std::vector<Tensor> run(const Tensor& /*input*/) override {
        // TODO: input(float32, cfg.layout) -> NPU 입력 형식(양자화 등) 변환 -> 실행 -> 출력
        return {};
    }
};

}  // namespace

std::unique_ptr<Backend> make_npu_backend(const Config& cfg) {
    return std::make_unique<NpuBackend>(cfg);
}
