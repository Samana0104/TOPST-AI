// 사용법 (TOPST 폴더에서):
//   ./cpp/build/topst --board d3-g --image samples/test.jpg [--dump] [--root .]
#include <chrono>
#include <filesystem>
#include <iostream>
#include <memory>
#include <opencv2/imgcodecs.hpp>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "TBackend.h"
#include "TConfig.h"
#include "TPost.h"
#include "TPre.h"

namespace
{
constexpr int EXIT_USAGE = 2;

int Usage()
{
    std::cerr << "usage: topst --board <name> --image <path> [--dump] [--root <TOPST dir>]\n";
    return EXIT_USAGE;
}
} // namespace

int main(int argc, char** argv)
{
    std::string board;
    std::string image;
    std::filesystem::path root = ".";
    bool doDump = false;

    for (int i = 1; i < argc; ++i)
    {
        const std::string a = argv[i];
        if (a == "--board" && i + 1 < argc)
        {
            board = argv[++i];
        }
        else if (a == "--image" && i + 1 < argc)
        {
            image = argv[++i];
        }
        else if (a == "--root" && i + 1 < argc)
        {
            root = argv[++i];
        }
        else if (a == "--dump")
        {
            doDump = true;
        }
        else
        {
            return Usage();
        }
    }
    if (board.empty() || image.empty())
    {
        return Usage();
    }

    try
    {
        const KTopst::TConfig cfg = KTopst::LoadConfig(root, board);
        const cv::Mat img = cv::imread(image);
        if (img.empty())
        {
            throw std::runtime_error("이미지를 열 수 없음: " + image);
        }

        const std::unique_ptr<KTopst::TBackend> backend = KTopst::CreateBackend(cfg);
        const KTopst::TTensor x = KTopst::Preprocess(img, cfg);

        const std::chrono::steady_clock::time_point t0 = std::chrono::steady_clock::now();
        const std::vector<KTopst::TTensor> outputs = backend->Run(x);
        const double ms =
            std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();

        std::cout << "[" << cfg.board << "/" << cfg.backend << "] infer=" << ms << " ms\n";

        if (doDump)
        {
            std::vector<std::pair<std::string, const KTopst::TTensor*>> tensors{{"input", &x}};
            for (size_t i = 0; i < outputs.size(); ++i)
            {
                tensors.emplace_back("out" + std::to_string(i), &outputs[i]);
            }
            KTopst::Dump(tensors, root / "outputs", std::filesystem::path(image).stem().string(), "cpp");
        }

        KTopst::Postprocess(outputs, cfg);
    }
    catch (const std::exception& e)
    {
        std::cerr << "error: " << e.what() << "\n";
        return 1;
    }
    return 0;
}
