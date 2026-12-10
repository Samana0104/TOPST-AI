#include "post.h"

#include <fstream>
#include <iostream>
#include <stdexcept>

namespace {

std::string shape_str(const std::vector<int64_t>& shape)
{
    std::string r = "[";
    for (size_t i = 0; i < shape.size(); ++i)
    {
        r += (i ? ", " : "") + std::to_string(shape[i]);
    }
    return r + "]";
}

}  // namespace

void postprocess(const std::vector<Tensor>& /*outputs*/, const Config& /*cfg*/)
{
    // TODO: 예) YOLO 박스 디코딩 + NMS
}

void dump(const std::vector<std::pair<std::string, const Tensor*>>& tensors,
          const std::filesystem::path& out_dir, const std::string& stem, const std::string& tag)
{
    std::filesystem::create_directories(out_dir);
    for (const auto& [name, t] : tensors)
    {
        const std::filesystem::path p = out_dir / (stem + "." + tag + "." + name + ".bin");
        std::ofstream f(p, std::ios::binary);
        if (!f)
        {
            throw std::runtime_error("쓰기 실패: " + p.string());
        }
        f.write(reinterpret_cast<const char*>(t->data.data()),
                static_cast<std::streamsize>(t->data.size() * sizeof(float)));
        std::cout << "  " << name << ": shape=" << shape_str(t->shape) << " -> " << p.string() << "\n";
    }
}
