#include "TProcess.h"

#include <algorithm>
#include <cstddef>
#include <fstream>
#include <iostream>
#include <opencv2/imgproc.hpp>
#include <stdexcept>

namespace KTopst
{
namespace
{
constexpr int CHANNELS = 3;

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

TLetterbox ComputeLetterbox(const int cols, const int rows, const TConfig& cfg)
{
    const int width = cfg.inputWidth;
    const int height = cfg.inputHeight;
    TLetterbox lb;
    if (!cfg.letterbox)
    {
        lb.ratioX = static_cast<double>(width) / cols;
        lb.ratioY = static_cast<double>(height) / rows;
        lb.newWidth = width;
        lb.newHeight = height;
        return lb;
    }
    const double r = std::min(static_cast<double>(width) / cols, static_cast<double>(height) / rows);
    lb.ratioX = r;
    lb.ratioY = r;
    // +0.5 후 버림으로 반올림
    lb.newWidth = static_cast<int>(cols * r + 0.5);
    lb.newHeight = static_cast<int>(rows * r + 0.5);
    lb.left = (width - lb.newWidth) / 2;
    lb.top = (height - lb.newHeight) / 2;
    return lb;
}

cv::Mat PrepareImage(const cv::Mat& bgr, const TConfig& cfg)
{
    const int width = cfg.inputWidth;
    const int height = cfg.inputHeight;
    cv::Mat img;

    if (cfg.letterbox)
    {
        const TLetterbox lb = ComputeLetterbox(bgr.cols, bgr.rows, cfg);
        cv::Mat resized;
        cv::resize(bgr, resized, cv::Size(lb.newWidth, lb.newHeight), 0, 0, cv::INTER_LINEAR);
        cv::copyMakeBorder(resized, img, lb.top, height - lb.newHeight - lb.top, lb.left, width - lb.newWidth - lb.left,
                           cv::BORDER_CONSTANT, cv::Scalar::all(cfg.padValue));
    }
    else
    {
        cv::resize(bgr, img, cv::Size(width, height), 0, 0, cv::INTER_LINEAR);
    }

    if (cfg.color == "RGB")
    {
        cv::cvtColor(img, img, cv::COLOR_BGR2RGB);
    }
    return img;
}

TTensor ToTensor(const cv::Mat& img, const TConfig& cfg)
{
    const int width = cfg.inputWidth;
    const int height = cfg.inputHeight;
    const bool nchw = cfg.layout == "NCHW";
    const size_t plane = static_cast<size_t>(width) * height;
    TTensor t;
    t.data.resize(plane * CHANNELS);
    t.shape = nchw ? std::vector<int64_t>{1, CHANNELS, height, width}
                   : std::vector<int64_t>{1, height, width, CHANNELS};

    for (int y = 0; y < height; ++y)
    {
        const cv::Vec3b* row = img.ptr<cv::Vec3b>(y);
        for (int x = 0; x < width; ++x)
        {
            const size_t pixel = static_cast<size_t>(y) * width + x;
            for (int c = 0; c < CHANNELS; ++c)
            {
                const float v = (static_cast<float>(row[x][c]) * cfg.scale - cfg.mean[c]) / cfg.std[c];
                const size_t idx = nchw ? c * plane + pixel : pixel * CHANNELS + c;
                t.data[idx] = v;
            }
        }
    }
    return t;
}

TTensor Preprocess(const cv::Mat& bgr, const TConfig& cfg)
{
    return ToTensor(PrepareImage(bgr, cfg), cfg);
}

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
