#pragma once
#include <cstdint>
#include <vector>

namespace KTopst
{
struct TTensor
{
    std::vector<float> data;
    std::vector<int64_t> shape;
};
} // namespace KTopst
