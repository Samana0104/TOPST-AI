#include "TVideoBenchmark.h"

#include <algorithm>
#include <chrono>
#include <cstddef>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include <opencv2/videoio.hpp>

#include "TNpu.h"
#include "TProcess.h"

namespace KTopst
{
namespace
{
constexpr int NPU_CLUSTER = 0;
constexpr int WARMUP_FRAMES = 5;

struct TFrameTiming
{
    double preprocessMs = 0.0;
    double npuMs = 0.0;
    double pipelineMs = 0.0;
    std::vector<float> detections;
};

double ElapsedMs(const std::chrono::steady_clock::time_point start,
                 const std::chrono::steady_clock::time_point end)
{
    return std::chrono::duration<double, std::milli>(end - start).count();
}

double Average(const std::vector<double>& values)
{
    double total = 0.0;
    for (const double value : values)
    {
        total += value;
    }
    return total / values.size();
}

double Percentile(std::vector<double> values, const double percentile)
{
    std::sort(values.begin(), values.end());
    const std::size_t index = static_cast<std::size_t>((values.size() - 1) * percentile);
    return values[index];
}

TFrameTiming ProcessFrame(TNpu& npu, const cv::Mat& frame)
{
    TFrameTiming timing;
    const std::chrono::steady_clock::time_point pipelineStart = std::chrono::steady_clock::now();

    const std::chrono::steady_clock::time_point preprocessStart = std::chrono::steady_clock::now();
    const cv::Mat input = PrepareImage(frame, npu.InputWidth(), npu.InputHeight());
    const std::chrono::steady_clock::time_point preprocessEnd = std::chrono::steady_clock::now();
    timing.preprocessMs = ElapsedMs(preprocessStart, preprocessEnd);

    const std::chrono::steady_clock::time_point npuStart = std::chrono::steady_clock::now();
    TTensor detections = npu.Run(input);
    const std::chrono::steady_clock::time_point npuEnd = std::chrono::steady_clock::now();
    timing.npuMs = ElapsedMs(npuStart, npuEnd);

    const TLetterbox letterbox = ComputeLetterbox(frame.cols, frame.rows, npu.InputWidth(), npu.InputHeight());
    const float frameWidth = static_cast<float>(frame.cols);
    const float frameHeight = static_cast<float>(frame.rows);
    const std::size_t detectionCount = detections.data.size() / DETECTION_FIELDS;
    for (std::size_t index = 0; index < detectionCount; ++index)
    {
        float* detection = &detections.data[index * DETECTION_FIELDS];
        detection[0] = std::clamp(static_cast<float>((detection[0] - letterbox.left) / letterbox.ratio), 0.0f, frameWidth);
        detection[1] = std::clamp(static_cast<float>((detection[1] - letterbox.top) / letterbox.ratio), 0.0f, frameHeight);
        detection[2] = std::clamp(static_cast<float>((detection[2] - letterbox.left) / letterbox.ratio), 0.0f, frameWidth);
        detection[3] = std::clamp(static_cast<float>((detection[3] - letterbox.top) / letterbox.ratio), 0.0f, frameHeight);
    }

    timing.detections = std::move(detections.data);
    timing.pipelineMs = ElapsedMs(pipelineStart, std::chrono::steady_clock::now());
    return timing;
}

const TConfig& SelectModel(const std::vector<TConfig>& models, const std::string& modelName)
{
    if (models.empty())
    {
        throw std::runtime_error("config.json 에 모델이 없습니다");
    }
    if (modelName.empty())
    {
        return models.front();
    }
    const auto found = std::find_if(models.begin(), models.end(), [&modelName](const TConfig& model)
    {
        return model.name == modelName;
    });
    if (found == models.end())
    {
        throw std::runtime_error("config.json 에 모델이 없습니다: " + modelName);
    }
    return *found;
}
} // namespace

void RunVideoBenchmark(const std::vector<TConfig>& models, const std::string& modelName,
                       const std::filesystem::path& root, const std::filesystem::path& modelDirectory,
                       const std::filesystem::path& videoPath, const std::filesystem::path& csvPath,
                       const std::filesystem::path& predictionsCsvPath)
{
    TConfig model = SelectModel(models, modelName);
    if (!modelDirectory.empty())
    {
        model.model = modelDirectory.is_absolute() ? modelDirectory : root / modelDirectory;
        model.name = model.model.filename().string();
    }
    cv::VideoCapture video(videoPath.string());
    if (!video.isOpened())
    {
        throw std::runtime_error("영상 파일을 열 수 없습니다: " + videoPath.string());
    }

    std::ofstream csv;
    if (!csvPath.empty())
    {
        csv.open(csvPath);
        if (!csv)
        {
            throw std::runtime_error("CSV 파일을 만들 수 없습니다: " + csvPath.string());
        }
        csv << "frame_index,decode_ms,preprocess_ms,npu_ms,pipeline_ms\n";
        csv << std::fixed << std::setprecision(3);
    }
    std::ofstream predictionsCsv;
    if (!predictionsCsvPath.empty())
    {
        predictionsCsv.open(predictionsCsvPath);
        if (!predictionsCsv)
        {
            throw std::runtime_error("예측 CSV 파일을 만들 수 없습니다: " + predictionsCsvPath.string());
        }
        predictionsCsv << "frame_index,cls,label,score,x1,y1,x2,y2\n";
        predictionsCsv << std::fixed << std::setprecision(5);
    }

    TNpu npu(model, NPU_CLUSTER);
    cv::Mat frame;
    int videoWidth = 0;
    int videoHeight = 0;
    for (int index = 0; index < WARMUP_FRAMES; ++index)
    {
        if (!video.read(frame) || frame.empty())
        {
            throw std::runtime_error("워밍업 프레임이 부족합니다 (필요: " + std::to_string(WARMUP_FRAMES) + ")");
        }
        if (index == 0)
        {
            videoWidth = frame.cols;
            videoHeight = frame.rows;
        }
        (void)ProcessFrame(npu, frame);
    }

    std::vector<double> decodeTimes;
    std::vector<double> preprocessTimes;
    std::vector<double> npuTimes;
    std::vector<double> pipelineTimes;
    const std::chrono::steady_clock::time_point wallStart = std::chrono::steady_clock::now();
    int frameIndex = WARMUP_FRAMES;
    while (true)
    {
        const std::chrono::steady_clock::time_point decodeStart = std::chrono::steady_clock::now();
        if (!video.read(frame) || frame.empty())
        {
            break;
        }
        const double decodeMs = ElapsedMs(decodeStart, std::chrono::steady_clock::now());
        const TFrameTiming timing = ProcessFrame(npu, frame);
        ++frameIndex;

        decodeTimes.push_back(decodeMs);
        preprocessTimes.push_back(timing.preprocessMs);
        npuTimes.push_back(timing.npuMs);
        pipelineTimes.push_back(timing.pipelineMs);
        if (csv)
        {
            csv << frameIndex << ',' << decodeMs << ',' << timing.preprocessMs << ',' << timing.npuMs << ','
                << timing.pipelineMs << '\n';
        }
        if (predictionsCsv)
        {
            const std::size_t detectionCount = timing.detections.size() / DETECTION_FIELDS;
            if (detectionCount == 0)
            {
                predictionsCsv << frameIndex << ",,,,,,,\n";
            }
            for (std::size_t index = 0; index < detectionCount; ++index)
            {
                const float* detection = &timing.detections[index * DETECTION_FIELDS];
                const int cls = static_cast<int>(detection[5]);
                const std::string label = cls >= 0 && static_cast<std::size_t>(cls) < model.labels.size()
                                              ? model.labels[static_cast<std::size_t>(cls)]
                                              : "unknown";
                predictionsCsv << frameIndex << ',' << cls << ',' << label << ',' << detection[4] << ','
                               << detection[0] << ',' << detection[1] << ',' << detection[2] << ',' << detection[3] << '\n';
            }
        }
    }
    const double wallSeconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - wallStart).count();
    if (pipelineTimes.empty())
    {
        throw std::runtime_error("워밍업 뒤에 측정할 프레임이 없습니다");
    }

    const double averagePipelineMs = Average(pipelineTimes);
    std::cout << std::fixed << std::setprecision(3)
              << "model: " << model.name << " (" << model.model.string() << ")\n"
              << "video: " << videoPath.string() << "\n"
              << "input: " << videoWidth << 'x' << videoHeight << ", video_fps=" << video.get(cv::CAP_PROP_FPS) << "\n"
              << "npu_cluster: " << NPU_CLUSTER << "\n"
              << "frames: measured=" << pipelineTimes.size() << ", warmup=" << WARMUP_FRAMES << "\n"
              << "decode_ms_avg: " << Average(decodeTimes) << " (separate)\n"
              << "preprocess_ms_avg: " << Average(preprocessTimes) << "\n"
              << "npu_ms_avg/p50/p95: " << Average(npuTimes) << '/' << Percentile(npuTimes, 0.50) << '/'
              << Percentile(npuTimes, 0.95) << "\n"
              << "pipeline_ms_avg/p50/p95: " << averagePipelineMs << '/' << Percentile(pipelineTimes, 0.50) << '/'
              << Percentile(pipelineTimes, 0.95) << "\n"
              << "pipeline_fps: " << 1000.0 / averagePipelineMs << " (decode excluded)\n"
              << "video_fps: " << pipelineTimes.size() / wallSeconds << " (decode included)\n";
    if (!csvPath.empty())
    {
        std::cout << "csv: " << csvPath.string() << "\n";
    }
    if (!predictionsCsvPath.empty())
    {
        std::cout << "predictions_csv: " << predictionsCsvPath.string() << "\n";
    }
}
} // namespace KTopst
