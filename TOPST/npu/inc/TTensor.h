#pragma once
#include <cstdint>
#include <vector>

namespace KTopst
{
constexpr int DETECTION_FIELDS = 6; // 검출 한 개: x1, y1, x2, y2, score, class

// TNpu 결과: shape {N, 6}, data 는 행 순서로 N * 6 개
struct TTensor
{
    std::vector<float> data;
    std::vector<int64_t> shape;
};
} // namespace KTopst
