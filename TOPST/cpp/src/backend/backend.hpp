#pragma once
#include <memory>
#include <vector>

#include "config.hpp"
#include "tensor.hpp"

class Backend {
public:
    virtual ~Backend() = default;
    virtual std::vector<Tensor> run(const Tensor& input) = 0;
};

// backend: "cpu" -> onnxruntime (D3-G), "npu" -> NPU SDK (AI-G)
std::unique_ptr<Backend> create_backend(const Config& cfg);

std::unique_ptr<Backend> make_cpu_backend(const Config& cfg);
std::unique_ptr<Backend> make_npu_backend(const Config& cfg);
