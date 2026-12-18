// AI-G MQTT 상주 추론 (TOPST 폴더에서): ./bin/topst [--root .]
// 브로커·토픽·모델 목록은 <root>/config.json, 모델별 설정은 <root>/<name>.json
#include <atomic>
#include <csignal>
#include <cstdio>
#include <filesystem>
#include <iostream>
#include <string>

#include "TConfig.h"
#include "TMqttClient.h"
#include "TVideoBenchmark.h"

namespace
{
constexpr int EXIT_USAGE = 2;

std::atomic<bool> stopRequested{false};

void OnStopSignal(int /*sig*/)
{
    stopRequested = true;
}

void PrintUsage()
{
    std::cerr << "usage: topst [--root <TOPST dir>] [--benchmark --video <file> [--model <name> | --model-dir <dir>] [--csv <file>] [--predictions-csv <file>]]\n";
}
} // namespace

int main(int argc, char** argv)
{
    std::filesystem::path root = ".";
    std::filesystem::path videoPath;
    std::filesystem::path csvPath;
    std::filesystem::path predictionsCsvPath;
    std::filesystem::path modelDirectory;
    std::string modelName;
    bool benchmarkMode = false;
    for (int i = 1; i < argc; ++i)
    {
        const std::string a = argv[i];
        if (a == "--benchmark")
        {
            benchmarkMode = true;
        }
        else if (a == "--root" && i + 1 < argc)
        {
            root = argv[++i];
        }
        else if (a == "--video" && i + 1 < argc)
        {
            videoPath = argv[++i];
        }
        else if (a == "--model" && i + 1 < argc)
        {
            modelName = argv[++i];
        }
        else if (a == "--model-dir" && i + 1 < argc)
        {
            modelDirectory = argv[++i];
        }
        else if (a == "--csv" && i + 1 < argc)
        {
            csvPath = argv[++i];
        }
        else if (a == "--predictions-csv" && i + 1 < argc)
        {
            predictionsCsvPath = argv[++i];
        }
        else
        {
            PrintUsage();
            return EXIT_USAGE;
        }
    }

    try
    {
        KTopst::TConfigManager::Instance().Load(root);
        if (benchmarkMode)
        {
            if (videoPath.empty())
            {
                PrintUsage();
                return EXIT_USAGE;
            }
            KTopst::RunVideoBenchmark(KTopst::TConfigManager::Instance().Models(), modelName, root, modelDirectory,
                                      videoPath, csvPath, predictionsCsvPath);
            return 0;
        }

        // shortcut: net.so(툴킷 후처리) 가 매 프레임 결과를 stdout 에 printf 한다. 툴킷 소스를 고치지 않으려고
        // stdout 을 버리고 우리 로그는 stderr 로 쓴다. 툴킷에서 로그를 끌 수 있게 되면 제거
        if (std::freopen("/dev/null", "w", stdout) == nullptr)
        {
            std::cerr << "warn: stdout 을 닫지 못함 (net.so 로그가 섞여 나온다)\n";
        }
        std::signal(SIGINT, OnStopSignal);
        std::signal(SIGTERM, OnStopSignal);

        KTopst::TMqttClient mqtt;
        std::cerr << "추론 시작 (Ctrl+C 로 종료)\n";
        mqtt.Run(stopRequested);
        std::cerr << "종료\n";
    }
    catch (const std::exception& e)
    {
        std::cerr << "error: " << e.what() << "\n";
        return 1;
    }
    return 0;
}
