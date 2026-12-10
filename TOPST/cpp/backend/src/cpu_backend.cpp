// D3-G: onnxruntime CPU 추론
#include <onnxruntime_cxx_api.h>

#include <stdexcept>
#include <string>

#include "backend.h"

namespace {

class CpuBackend final : public Backend
{
public:
    explicit CpuBackend(const Config& cfg) : env_(ORT_LOGGING_LEVEL_WARNING, "topst")
    {
        Ort::SessionOptions opts;
        opts.SetIntraOpNumThreads(cfg.num_threads);
        session_ = Ort::Session(env_, cfg.model.c_str(), opts);  // path::c_str() == ORTCHAR_T*

        Ort::AllocatorWithDefaultOptions alloc;
        for (size_t i = 0; i < session_.GetInputCount(); ++i)
        {
            in_names_.emplace_back(session_.GetInputNameAllocated(i, alloc).get());
        }
        for (size_t i = 0; i < session_.GetOutputCount(); ++i)
        {
            out_names_.emplace_back(session_.GetOutputNameAllocated(i, alloc).get());
        }
        for (const std::string& s : in_names_)
        {
            in_ptrs_.push_back(s.c_str());
        }
        for (const std::string& s : out_names_)
        {
            out_ptrs_.push_back(s.c_str());
        }
    }

    std::vector<Tensor> run(const Tensor& input) override
    {
        const Ort::MemoryInfo mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
        Ort::Value x = Ort::Value::CreateTensor<float>(
            mem, const_cast<float*>(input.data.data()), input.data.size(),
            input.shape.data(), input.shape.size());

        // 입력이 1개인 모델 기준
        std::vector<Ort::Value> outs = session_.Run(Ort::RunOptions{nullptr}, in_ptrs_.data(), &x, 1,
                                                    out_ptrs_.data(), out_ptrs_.size());

        std::vector<Tensor> result;
        for (const Ort::Value& o : outs)
        {
            const Ort::TensorTypeAndShapeInfo info = o.GetTensorTypeAndShapeInfo();
            if (info.GetElementType() != ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT)
            {
                throw std::runtime_error("float32 이 아닌 출력은 아직 미지원");
            }
            Tensor t;
            t.shape = info.GetShape();
            const float* p = o.GetTensorData<float>();
            t.data.assign(p, p + info.GetElementCount());
            result.push_back(std::move(t));
        }
        return result;
    }

private:
    Ort::Env env_;
    Ort::Session session_{nullptr};
    std::vector<std::string> in_names_;
    std::vector<std::string> out_names_;
    std::vector<const char*> in_ptrs_;
    std::vector<const char*> out_ptrs_;
};

}  // namespace

std::unique_ptr<Backend> make_cpu_backend(const Config& cfg)
{
    return std::make_unique<CpuBackend>(cfg);
}
