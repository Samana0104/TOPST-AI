#include "backend.h"

#include <stdexcept>

std::unique_ptr<Backend> create_backend(const Config& cfg)
{
    if (cfg.backend == "cpu")
    {
        return make_cpu_backend(cfg);
    }
    if (cfg.backend == "npu")
    {
        return make_npu_backend(cfg);
    }
    throw std::runtime_error("unknown backend: " + cfg.backend);
}
