// AI-G MQTT 상주 추론 (TOPST 폴더에서): ./bin/topst --board ai-g [--root .]
// 브로커·토픽은 <root>/config.json, 모델·전처리는 <root>/<board>.json
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <iostream>
#include <opencv2/imgcodecs.hpp>
#include <string>
#include <vector>

#include "TConfig.h"
#include "TMqttClient.h"
#include "TNpu.h"
#include "TProcess.h"

namespace
{
constexpr int EXIT_USAGE = 2;
constexpr std::chrono::milliseconds FRAME_WAIT{500}; // 종료 신호를 이 간격으로 확인
constexpr std::chrono::seconds REPORT_INTERVAL{5};

std::atomic<bool> stopRequested{false};

void OnStopSignal(int /*sig*/)
{
    stopRequested = true;
}

void PrintUsage()
{
    std::cerr << "usage: topst --board <name> [--root <TOPST dir>]   (MQTT 설정은 <root>/config.json)\n";
}

double ElapsedMs(const std::chrono::steady_clock::time_point start)
{
    const std::chrono::duration<double, std::milli> elapsed = std::chrono::steady_clock::now() - start;
    return elapsed.count();
}

void ServeMqtt()
{
    const KTopst::TConfig& cfg = KTopst::TConfigManager::Instance().Board();
    // shortcut: net.so(툴킷 후처리) 가 매 프레임 결과를 stdout 에 printf 한다. 툴킷 소스를 고치지 않으려고
    // 상주 모드에서는 stdout 을 버리고 우리 로그는 stderr 로 쓴다. 툴킷에서 로그를 끌 수 있게 되면 제거
    if (std::freopen("/dev/null", "w", stdout) == nullptr)
    {
        std::cerr << "warn: stdout 을 닫지 못함 (net.so 로그가 섞여 나온다)\n";
    }
    std::signal(SIGINT, OnStopSignal);
    std::signal(SIGTERM, OnStopSignal);

    KTopst::TNpu npu(cfg);
    KTopst::TMqttClient mqtt;
    std::cerr << "[" << cfg.board << "] 추론 시작 (Ctrl+C 로 종료)\n";

    std::vector<uint8_t> jpg;
    std::string sourceTopic;
    int frames = 0;
    double inferTotalMs = 0.0;
    std::chrono::steady_clock::time_point lastReport = std::chrono::steady_clock::now();
    while (!stopRequested)
    {
        const bool hasFrame = mqtt.WaitMessage(sourceTopic, jpg, FRAME_WAIT);
        if (hasFrame && mqtt.ModelEnabled(sourceTopic))
        {
            const cv::Mat img = cv::imdecode(jpg, cv::IMREAD_COLOR);
            if (img.empty())
            {
                std::cerr << "warn: JPEG 디코딩 실패 (" << jpg.size() << " bytes)\n";
                continue;
            }
            const cv::Mat input = KTopst::PrepareImage(img, cfg);
            const std::chrono::steady_clock::time_point t0 = std::chrono::steady_clock::now();
            const KTopst::TTensor detections = npu.Run(input);
            const double ms = ElapsedMs(t0);
            mqtt.PublishResult(sourceTopic, img, detections, ms);
            ++frames;
            inferTotalMs += ms;
        }

        if (std::chrono::steady_clock::now() - lastReport >= REPORT_INTERVAL)
        {
            const double seconds = ElapsedMs(lastReport) / 1000.0;
            std::cerr << "[" << cfg.board << "] " << frames / seconds << " fps, infer "
                      << (frames ? inferTotalMs / frames : 0.0) << " ms, mqtt "
                      << (mqtt.IsConnected() ? "연결됨" : "끊김") << "\n";
            frames = 0;
            inferTotalMs = 0.0;
            lastReport = std::chrono::steady_clock::now();
        }
    }
    std::cerr << "[" << cfg.board << "] 종료\n";
}
} // namespace

int main(int argc, char** argv)
{
    std::string board;
    std::filesystem::path root = ".";

    for (int i = 1; i < argc; ++i)
    {
        const std::string a = argv[i];
        if (a == "--board" && i + 1 < argc)
        {
            board = argv[++i];
        }
        else if (a == "--root" && i + 1 < argc)
        {
            root = argv[++i];
        }
        else
        {
            PrintUsage();
            return EXIT_USAGE;
        }
    }
    if (board.empty())
    {
        PrintUsage();
        return EXIT_USAGE;
    }

    try
    {
        KTopst::TConfigManager::Instance().Load(root, board);
        ServeMqtt();
    }
    catch (const std::exception& e)
    {
        std::cerr << "error: " << e.what() << "\n";
        return 1;
    }
    return 0;
}
