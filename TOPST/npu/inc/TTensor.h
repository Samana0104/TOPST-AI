#pragma once
#include <cstdint>
#include <vector>

namespace KTopst
{
// TNpu 결과: shape {N, 6}, data 는 행 순서로 N * 6 개
struct TTensor
{
    std::vector<float> data;
    std::vector<int64_t> shape;
};
} // namespace KTopst
