#pragma once
#include <filesystem>
#include <string>
#include <utility>
#include <vector>

#include "TConfig.h"
#include "TTensor.h"

namespace KTopst
{
// TODO: 모델에 맞는 후처리 (python/post/post.py 의 postprocess 와 같은 로직)
void Postprocess(const std::vector<TTensor>& outputs, const TConfig& cfg);

// float32 raw 로 저장. 파일명: <stem>.<tag>.<name>.bin  (python/compare.py 로 비교)
void Dump(const std::vector<std::pair<std::string, const TTensor*>>& tensors,
          const std::filesystem::path& outDir, const std::string& stem, const std::string& tag);
} // namespace KTopst
