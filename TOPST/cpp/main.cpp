// 사용법 (TOPST 폴더에서):
//   ./cpp/build/topst --board d3-g --image samples/test.jpg [--dump] [--root .]
//   ./bin/topst --board ai-g --mqtt 10.10.16.136 [--mqtt-port 1883]    (AI-G 상주: 카메라 프레임 -> 결과 publish)
#include <algorithm>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <memory>
#include <opencv2/imgcodecs.hpp>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "TBackend.h"
#include "TConfig.h"
#include "TMqttClient.h"
#include "TPost.h"
#include "TPre.h"

namespace
{
constexpr int EXIT_USAGE = 2;
constexpr int DEFAULT_MQTT_PORT = 1883;
// Client 프레임 토픽을 포함하는 구독 패턴
const std::string FRAME_TOPIC = "topst/+/frame";
const std::string RESULT_TOPIC_PREFIX = "topst/"; // + <board>/result, D3-G 는 topst/+/result 를 구독
const std::string INFERENCE_MODE_TOPIC = "topst/inference/mode";
constexpr std::chrono::milliseconds FRAME_WAIT{500}; // 종료 신호를 이 간격으로 확인
constexpr std::chrono::seconds REPORT_INTERVAL{5};
constexpr int DETECTION_FIELDS = 6; // x1, y1, x2, y2, score, class (TNpuBackend 출력)

std::atomic<bool> stopRequested{false};

void OnStopSignal(int /*sig*/)
{
    stopRequested = true;
}

int Usage()
{
    std::cerr << "usage: topst --board <name> --image <path> [--dump] [--root <TOPST dir>]\n"
                 "       topst --board <name> --mqtt <broker host> [--mqtt-port 1883] [--root <TOPST dir>]\n";
    return EXIT_USAGE;
}

double ElapsedMs(const std::chrono::steady_clock::time_point start)
{
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
}

std::string EscapeJson(const std::string& value)
{
    std::string escaped;
    for (const unsigned char c : value)
    {
        switch (c)
        {
        case '"':
            escaped += "\\\"";
            break;
        case '\\':
            escaped += "\\\\";
            break;
        case '\b':
            escaped += "\\b";
            break;
        case '\f':
            escaped += "\\f";
            break;
        case '\n':
            escaped += "\\n";
            break;
        case '\r':
            escaped += "\\r";
            break;
        case '\t':
            escaped += "\\t";
            break;
        default:
            if (c < 0x20)
            {
                constexpr char HEX[] = "0123456789abcdef";
                escaped += "\\u00";
                escaped += HEX[c >> 4];
                escaped += HEX[c & 0x0f];
            }
            else
            {
                escaped += static_cast<char>(c);
            }
            break;
        }
    }
    return escaped;
}

std::string JsonStrings(const std::vector<std::string>& values)
{
    std::string out = "[";
    for (size_t i = 0; i < values.size(); ++i)
    {
        out += (i ? ",\"" : "\"") + EscapeJson(values[i]) + "\"";
    }
    return out + "]";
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
std::string ResultJson(const KTopst::TConfig& cfg, const std::string& frameTopic, const cv::Mat& img,
                       const KTopst::TTensor& det, const double inferMs)
{
    const KTopst::TLetterbox lb = KTopst::ComputeLetterbox(img.cols, img.rows, cfg);
    std::ostringstream out;
    out << "{\"board\":\"" << cfg.board << "\",\"frame_topic\":\"" << EscapeJson(frameTopic)
        << "\",\"labels\":" << JsonStrings(cfg.labels) << ",\"alert_labels\":" << JsonStrings(cfg.alertLabels)
        << ",\"width\":" << img.cols << ",\"height\":" << img.rows
        << ",\"infer_ms\":" << inferMs << ",\"detections\":[";
    const size_t count = det.data.size() / DETECTION_FIELDS;
    for (size_t i = 0; i < count; ++i)
    {
        const float* d = &det.data[i * DETECTION_FIELDS];
        const double x1 = std::clamp((d[0] - lb.left) / lb.ratioX, 0.0, static_cast<double>(img.cols));
        const double y1 = std::clamp((d[1] - lb.top) / lb.ratioY, 0.0, static_cast<double>(img.rows));
        const double x2 = std::clamp((d[2] - lb.left) / lb.ratioX, 0.0, static_cast<double>(img.cols));
        const double y2 = std::clamp((d[3] - lb.top) / lb.ratioY, 0.0, static_cast<double>(img.rows));
        out << (i ? "," : "") << "{\"cls\":" << static_cast<int>(d[5]) << ",\"score\":" << d[4] << ",\"box\":["
            << x1 << "," << y1 << "," << x2 << "," << y2 << "]}";
    }
    out << "]}";
    return out.str();
}

int ServeMqtt(const KTopst::TConfig& cfg, const std::string& host, const int port)
{
    // shortcut: net.so(툴킷 후처리) 가 매 프레임 결과를 stdout 에 printf 한다. 툴킷 소스를 고치지 않으려고
    // 상주 모드에서는 stdout 을 버리고 우리 로그는 stderr 로 쓴다. 툴킷에서 로그를 끌 수 있게 되면 제거
    if (std::freopen("/dev/null", "w", stdout) == nullptr)
    {
        std::cerr << "warn: stdout 을 닫지 못함 (net.so 로그가 섞여 나온다)\n";
    }
    std::signal(SIGINT, OnStopSignal);
    std::signal(SIGTERM, OnStopSignal);

    const std::unique_ptr<KTopst::TBackend> backend = KTopst::CreateBackend(cfg);
    const char* configuredFrameTopic = std::getenv("FRAME_TOPIC");
    const std::string frameTopic = configuredFrameTopic != nullptr && *configuredFrameTopic != '\0'
        ? configuredFrameTopic : FRAME_TOPIC;
    KTopst::TMqttClient mqtt(host, port, "topst-" + cfg.board, frameTopic, INFERENCE_MODE_TOPIC);
    const std::string resultTopic = RESULT_TOPIC_PREFIX + cfg.board + "/result";
    std::cerr << "[" << cfg.board << "] mqtt://" << host << ":" << port << "  " << frameTopic << " -> "
              << resultTopic << "  (제어: " << INFERENCE_MODE_TOPIC << ", Ctrl+C 로 종료)\n";

    std::string mode = "both";
    std::vector<uint8_t> jpg;
    std::string sourceTopic;
    int frames = 0;
    double inferTotalMs = 0.0;
    std::chrono::steady_clock::time_point lastReport = std::chrono::steady_clock::now();
    while (!stopRequested)
    {
        const bool hasFrame = mqtt.WaitMessage(sourceTopic, jpg, FRAME_WAIT);
        std::string requestedMode = mode;
        if (mqtt.TakeControlUpdate(requestedMode))
        {
            mode = requestedMode;
            std::cerr << "[" << cfg.board << "] 추론 모드: " << mode << "\n";
        }
        if (hasFrame && ModelEnabled(cfg.board, mode))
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
            mqtt.Publish(resultTopic, ResultJson(cfg, sourceTopic, img, outputs[0], ms));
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
    return 0;
}
} // namespace

int main(int argc, char** argv)
{
    std::string board;
    std::string image;
    std::string mqttHost;
    int mqttPort = DEFAULT_MQTT_PORT;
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
        else if (a == "--mqtt" && i + 1 < argc)
        {
            mqttHost = argv[++i];
        }
        else if (a == "--mqtt-port" && i + 1 < argc)
        {
            try
            {
                mqttPort = std::stoi(argv[++i]);
            }
            catch (const std::exception&)
            {
                return Usage();
            }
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
    // 이미지 한 장 또는 MQTT 상주 중 하나
    if (board.empty() || image.empty() == mqttHost.empty())
    {
        return Usage();
    }

    try
    {
        const KTopst::TConfig cfg = KTopst::LoadConfig(root, board);
        if (!mqttHost.empty())
        {
            return ServeMqtt(cfg, mqttHost, mqttPort);
        }

        const cv::Mat img = cv::imread(image);
        if (img.empty())
        {
            throw std::runtime_error("이미지를 열 수 없음: " + image);
        }

        const std::unique_ptr<KTopst::TBackend> backend = KTopst::CreateBackend(cfg);
        const KTopst::TTensor x = KTopst::Preprocess(img, cfg);

        const std::chrono::steady_clock::time_point t0 = std::chrono::steady_clock::now();
        const std::vector<KTopst::TTensor> outputs = backend->Run(x);
        const double ms = ElapsedMs(t0);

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
