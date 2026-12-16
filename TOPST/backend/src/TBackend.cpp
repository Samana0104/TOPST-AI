#include "TBackend.h"

#include <stdexcept>

#include "TProcess.h"

namespace KTopst
{
std::vector<TTensor> TBackend::RunImage(const cv::Mat& image, const TConfig& cfg)
{
    return Run(ToTensor(image, cfg));
}

std::unique_ptr<TBackend> CreateBackend(const TConfig& cfg)
{
    if (cfg.backend != "npu")
    {
        throw std::runtime_error("지원하지 않는 backend: " + cfg.backend + " (npu 만 지원)");
    }
    std::unique_ptr<TBackend> backend = MakeNpuBackend(cfg);
    return backend;
}
} // namespace KTopst
