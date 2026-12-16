#pragma once
#include <filesystem>
#include <string>
#include <utility>
#include <vector>

#include "TConfig.h"
#include "TTensor.h"

namespace KTopst
{
// TODO: 모델에 맞는 후처리
void Postprocess(const std::vector<TTensor>& outputs, const TConfig& cfg);

// float32 raw 로 저장. 파일명: <stem>.<tag>.<name>.bin
void Dump(const std::vector<std::pair<std::string, const TTensor*>>& tensors,
          const std::filesystem::path& outDir, const std::string& stem, const std::string& tag);
} // namespace KTopst
