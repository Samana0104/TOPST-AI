#pragma once
#include <memory>
#include <vector>

#include "config.h"
#include "tensor.h"

class Backend
{
public:
    Backend() = default;
    virtual ~Backend() = default;
    // 장치·세션 핸들을 들고 있어서 복사하지 않는다
    Backend(const Backend&) = delete;
    Backend& operator=(const Backend&) = delete;

    [[nodiscard]] virtual std::vector<Tensor> run(const Tensor& input) = 0;
};

// backend: "cpu" -> onnxruntime (D3-G), "npu" -> NPU (AI-G)
[[nodiscard]] std::unique_ptr<Backend> create_backend(const Config& cfg);

[[nodiscard]] std::unique_ptr<Backend> make_cpu_backend(const Config& cfg);
[[nodiscard]] std::unique_ptr<Backend> make_npu_backend(const Config& cfg);
