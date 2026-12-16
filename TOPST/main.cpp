// AI-G MQTT 상주 추론 (TOPST 폴더에서): ./bin/topst --board ai-g [--root .]
// 브로커·토픽은 <root>/config.json, 모델·전처리는 <root>/<board>.json
#include <algorithm>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <iostream>
#include <memory>
#include <nlohmann/json.hpp>
#include <opencv2/imgcodecs.hpp>
#include <stdexcept>
#include <string>
#include <vector>

#include "TBackend.h"
#include "TConfig.h"
#include "TMqttClient.h"
#include "TProcess.h"

namespace
{
constexpr int EXIT_USAGE = 2;
const std::string BOARD_PLACEHOLDER = "{board}"; // config.json 의 result_topic 안에서 보드 이름으로 바뀐다
constexpr std::chrono::milliseconds FRAME_WAIT{500}; // 종료 신호를 이 간격으로 확인
constexpr std::chrono::seconds REPORT_INTERVAL{5};
constexpr int DETECTION_FIELDS = 6; // x1, y1, x2, y2, score, class (TNpuBackend 출력)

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

bool ModelEnabled(const std::string& board, const std::string& mode)
{
    if (board == "ai-g-fire")
    {
        return mode == "fire" || mode == "both";
    }
    return mode == "construction" || mode == "both";
}

// {"board":..,"frame_topic":..,"labels":[..],"alert_labels":[..],"width":..,"height":..,"infer_ms":..,"detections":[...]}
// 박스는 원본(카메라) 이미지 픽셀 기준
std::string ResultJson(const std::string& frameTopic, const cv::Mat& img, const KTopst::TTensor& det,
                       const double inferMs)
{
    const KTopst::TConfig& cfg = KTopst::TConfigManager::Instance().Board();
    const KTopst::TLetterbox lb = KTopst::ComputeLetterbox(img.cols, img.rows, cfg);
    nlohmann::json detections = nlohmann::json::array();
    const size_t count = det.data.size() / DETECTION_FIELDS;
    for (size_t i = 0; i < count; ++i)
    {
        const float* d = &det.data[i * DETECTION_FIELDS];
        const double x1 = std::clamp((d[0] - lb.left) / lb.ratioX, 0.0, static_cast<double>(img.cols));
        const double y1 = std::clamp((d[1] - lb.top) / lb.ratioY, 0.0, static_cast<double>(img.rows));
        const double x2 = std::clamp((d[2] - lb.left) / lb.ratioX, 0.0, static_cast<double>(img.cols));
        const double y2 = std::clamp((d[3] - lb.top) / lb.ratioY, 0.0, static_cast<double>(img.rows));
        detections.push_back({{"cls", static_cast<int>(d[5])}, {"score", d[4]}, {"box", {x1, y1, x2, y2}}});
    }
    const nlohmann::json result = {
        {"board", cfg.board},
        {"frame_topic", frameTopic},
        {"labels", cfg.labels},
        {"alert_labels", cfg.alertLabels},
        {"width", img.cols},
        {"height", img.rows},
        {"infer_ms", inferMs},
        {"detections", detections},
    };
    // NaN 은 null, 잘못된 UTF-8 은 대체 문자로 쓴다. 기본 설정은 예외를 던져 상주 루프가 멈춘다
    const std::string text = result.dump(-1, ' ', false, nlohmann::json::error_handler_t::replace);
    return text;
}

void ServeMqtt()
{
    const KTopst::TConfig& cfg = KTopst::TConfigManager::Instance().Board();
    const KTopst::TMqttConfig& mqttCfg = KTopst::TConfigManager::Instance().Mqtt();
    // shortcut: net.so(툴킷 후처리) 가 매 프레임 결과를 stdout 에 printf 한다. 툴킷 소스를 고치지 않으려고
    // 상주 모드에서는 stdout 을 버리고 우리 로그는 stderr 로 쓴다. 툴킷에서 로그를 끌 수 있게 되면 제거
    if (std::freopen("/dev/null", "w", stdout) == nullptr)
    {
        std::cerr << "warn: stdout 을 닫지 못함 (net.so 로그가 섞여 나온다)\n";
    }
    std::signal(SIGINT, OnStopSignal);
    std::signal(SIGTERM, OnStopSignal);

    const std::unique_ptr<KTopst::TBackend> backend = KTopst::CreateBackend(cfg);
    KTopst::TMqttClient mqtt("topst-" + cfg.board);
    std::string resultTopic = mqttCfg.resultTopic;
    const size_t placeholder = resultTopic.find(BOARD_PLACEHOLDER);
    if (placeholder != std::string::npos)
    {
        resultTopic.replace(placeholder, BOARD_PLACEHOLDER.size(), cfg.board);
    }
    std::cerr << "[" << cfg.board << "] mqtt://" << mqttCfg.broker << ":" << mqttCfg.port << "  " << mqttCfg.frameTopic
              << " -> " << resultTopic << "  (제어: " << mqttCfg.modeTopic << ", Ctrl+C 로 종료)\n";

    std::vector<uint8_t> jpg;
    std::string sourceTopic;
    int frames = 0;
    double inferTotalMs = 0.0;
    std::chrono::steady_clock::time_point lastReport = std::chrono::steady_clock::now();
    while (!stopRequested)
    {
        const bool hasFrame = mqtt.WaitMessage(sourceTopic, jpg, FRAME_WAIT);
        if (hasFrame && ModelEnabled(cfg.board, mqtt.ModeFor(sourceTopic)))
        {
            const cv::Mat img = cv::imdecode(jpg, cv::IMREAD_COLOR);
            if (img.empty())
            {
                std::cerr << "warn: JPEG 디코딩 실패 (" << jpg.size() << " bytes)\n";
                continue;
            }
            const cv::Mat input = KTopst::PrepareImage(img, cfg);
            const std::chrono::steady_clock::time_point t0 = std::chrono::steady_clock::now();
            const std::vector<KTopst::TTensor> outputs = backend->RunImage(input, cfg);
            const double ms = ElapsedMs(t0);
            if (outputs.size() != 1 || outputs[0].shape.size() != 2 || outputs[0].shape[1] != DETECTION_FIELDS)
            {
                throw std::runtime_error("MQTT 모드는 detection 결과 {N, 6} 를 내는 백엔드(npu)만 지원");
            }
            mqtt.Publish(resultTopic, ResultJson(sourceTopic, img, outputs[0], ms));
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
