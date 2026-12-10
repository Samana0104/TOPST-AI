#pragma once
#include <filesystem>
#include <string>
#include <utility>
#include <vector>

#include "config.hpp"
#include "tensor.hpp"

// TODO: 모델에 맞는 후처리 (python/post/post.py 의 postprocess 와 같은 로직)
void postprocess(const std::vector<Tensor>& outputs, const Config& cfg);

// float32 raw 로 저장. 파일명: <stem>.<tag>.<name>.bin  (python/compare.py 로 비교)
void dump(const std::vector<std::pair<std::string, const Tensor*>>& tensors,
          const std::filesystem::path& out_dir, const std::string& stem, const std::string& tag);
