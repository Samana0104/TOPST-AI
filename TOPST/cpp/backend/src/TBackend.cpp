#include "TBackend.h"

#include <stdexcept>

namespace KTopst
{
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
