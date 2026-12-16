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
    if (cfg.backend == "cpu")
    {
        return MakeCpuBackend(cfg);
    }
    if (cfg.backend == "npu")
    {
        return MakeNpuBackend(cfg);
    }
    throw std::runtime_error("unknown backend: " + cfg.backend);
}
} // namespace KTopst
