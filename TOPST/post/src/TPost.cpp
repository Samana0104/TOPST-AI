#include "TPost.h"

#include <fstream>
#include <iostream>
#include <stdexcept>

namespace KTopst
{
namespace
{
std::string ShapeString(const std::vector<int64_t>& shape)
{
    std::string r = "[";
    for (size_t i = 0; i < shape.size(); ++i)
    {
        r += (i ? ", " : "") + std::to_string(shape[i]);
    }
    return r + "]";
}
} // namespace

void Postprocess(const std::vector<TTensor>& /*outputs*/, const TConfig& /*cfg*/)
{
    // TODO: 예) YOLO 박스 디코딩 + NMS
}

void Dump(const std::vector<std::pair<std::string, const TTensor*>>& tensors,
          const std::filesystem::path& outDir, const std::string& stem, const std::string& tag)
{
    std::filesystem::create_directories(outDir);
    for (const auto& [name, t] : tensors)
    {
        const std::filesystem::path p = outDir / (stem + "." + tag + "." + name + ".bin");
        std::ofstream f(p, std::ios::binary);
        if (!f)
        {
            throw std::runtime_error("쓰기 실패: " + p.string());
        }
        f.write(reinterpret_cast<const char*>(t->data.data()),
                static_cast<std::streamsize>(t->data.size() * sizeof(float)));
        std::cout << "  " << name << ": shape=" << ShapeString(t->shape) << " -> " << p.string() << "\n";
    }
}
} // namespace KTopst
