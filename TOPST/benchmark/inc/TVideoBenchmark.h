#pragma once
#include <filesystem>
#include <string>
#include <vector>

#include "TConfig.h"

namespace KTopst
{
void RunVideoBenchmark(const std::vector<TConfig>& models, const std::string& modelName,
                       const std::filesystem::path& root, const std::filesystem::path& modelDirectory,
                       const std::filesystem::path& videoPath, const std::filesystem::path& csvPath,
                       const std::filesystem::path& predictionsCsvPath);
} // namespace KTopst
