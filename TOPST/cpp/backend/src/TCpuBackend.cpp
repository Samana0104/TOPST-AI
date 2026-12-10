// D3-G: onnxruntime CPU 추론
#include <onnxruntime_cxx_api.h>

#include <stdexcept>
#include <string>

#include "TBackend.h"

namespace KTopst
{
namespace
{
class TCpuBackend final : public TBackend
{
public:
    explicit TCpuBackend(const TConfig& cfg) : env(ORT_LOGGING_LEVEL_WARNING, "topst")
    {
        Ort::SessionOptions opts;
        opts.SetIntraOpNumThreads(cfg.numThreads);
        session = Ort::Session(env, cfg.model.c_str(), opts); // path::c_str() == ORTCHAR_T*

        Ort::AllocatorWithDefaultOptions alloc;
        for (size_t i = 0; i < session.GetInputCount(); ++i)
        {
            inNames.emplace_back(session.GetInputNameAllocated(i, alloc).get());
        }
        for (size_t i = 0; i < session.GetOutputCount(); ++i)
        {
            outNames.emplace_back(session.GetOutputNameAllocated(i, alloc).get());
        }
        for (const std::string& s : inNames)
        {
            inPtrs.push_back(s.c_str());
        }
        for (const std::string& s : outNames)
        {
            outPtrs.push_back(s.c_str());
        }
    }

    std::vector<TTensor> Run(const TTensor& input) override
    {
        const Ort::MemoryInfo mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
        Ort::Value x = Ort::Value::CreateTensor<float>(
            mem, const_cast<float*>(input.data.data()), input.data.size(),
            input.shape.data(), input.shape.size());

        // 입력이 1개인 모델 기준
        std::vector<Ort::Value> outs = session.Run(Ort::RunOptions{nullptr}, inPtrs.data(), &x, 1,
                                                   outPtrs.data(), outPtrs.size());

        std::vector<TTensor> result;
        for (const Ort::Value& o : outs)
        {
            const Ort::TensorTypeAndShapeInfo info = o.GetTensorTypeAndShapeInfo();
            if (info.GetElementType() != ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT)
            {
                throw std::runtime_error("float32 이 아닌 출력은 아직 미지원");
            }
            TTensor t;
            t.shape = info.GetShape();
            const float* p = o.GetTensorData<float>();
            t.data.assign(p, p + info.GetElementCount());
            result.push_back(std::move(t));
        }
        return result;
    }

private:
    Ort::Env env;
    Ort::Session session{nullptr};
    std::vector<std::string> inNames;
    std::vector<std::string> outNames;
    std::vector<const char*> inPtrs;
    std::vector<const char*> outPtrs;
};
} // namespace

std::unique_ptr<TBackend> MakeCpuBackend(const TConfig& cfg)
{
    return std::make_unique<TCpuBackend>(cfg);
}
} // namespace KTopst
