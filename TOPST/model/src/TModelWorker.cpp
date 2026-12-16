#include "TModelWorker.h"

#include <algorithm>
#include <chrono>
#include <cstddef>
#include <exception>
#include <iostream>
#include <opencv2/core.hpp>
#include <utility>

#include "TProcess.h"

namespace KTopst
{
namespace
{
constexpr std::size_t MAX_PENDING_TOPICS = 16; // TMqttClient 와 같은 카메라 수 상한
// condition_variable::wait() 는 D3-G libstdc++ 의 GLIBCXX_3.4.30 로 링크돼 AI-G(3.4.29 까지)에서 실행이 안 된다.
// wait_for 는 예전 심볼로 링크되어 이 간격으로 깨어나 다시 기다린다
constexpr std::chrono::milliseconds IDLE_WAIT{500};
} // namespace

TModelWorker::TModelWorker(const TConfig& cfg, TResultHandler onResult)
    : config(cfg), npu(cfg), onResult(std::move(onResult)), thread(&TModelWorker::Loop, this)
{
}

TModelWorker::~TModelWorker()
{
    {
        std::scoped_lock lock(mutex);
        stopping = true;
    }
    frameArrived.notify_all();
    thread.join();
}

const TConfig& TModelWorker::Config() const
{
    return config;
}

void TModelWorker::Submit(const std::string& frameTopic, std::shared_ptr<const cv::Mat> frame)
{
    {
        std::scoped_lock lock(mutex);
        const auto pending = pendingFrames.find(frameTopic);
        if (pending != pendingFrames.end())
        {
            pending->second = std::move(frame);
            ++stats.dropped;
        }
        else if (pendingFrames.size() >= MAX_PENDING_TOPICS)
        {
            ++stats.dropped;
            return;
        }
        else
        {
            pendingTopics.push_back(frameTopic);
            pendingFrames.emplace(frameTopic, std::move(frame));
        }
    }
    frameArrived.notify_one();
}

TWorkerStats TModelWorker::TakeStats()
{
    std::scoped_lock lock(mutex);
    const TWorkerStats taken = stats;
    stats = TWorkerStats{};
    return taken;
}

bool TModelWorker::Failed() const
{
    return failed;
}

void TModelWorker::Loop()
{
    while (true)
    {
        std::string frameTopic;
        std::shared_ptr<const cv::Mat> frame;
        {
            std::unique_lock<std::mutex> lock(mutex);
            while (!frameArrived.wait_for(lock, IDLE_WAIT, [this] { return stopping || !pendingTopics.empty(); }))
            {
            }
            if (stopping)
            {
                return;
            }
            frameTopic = std::move(pendingTopics.front());
            pendingTopics.pop_front();
            const auto pending = pendingFrames.find(frameTopic);
            frame = std::move(pending->second);
            pendingFrames.erase(pending);
        }

        // 스레드 밖으로 예외가 나가면 프로그램이 바로 죽는다. 표시만 하고 TMqttClient::Run 이 종료시킨다
        try
        {
            const std::chrono::steady_clock::time_point t0 = std::chrono::steady_clock::now();
            const TTensor det = Infer(*frame);
            const std::chrono::duration<double, std::milli> elapsed = std::chrono::steady_clock::now() - t0;
            onResult(config, frameTopic, *frame, det, elapsed.count());
            std::scoped_lock lock(mutex);
            ++stats.frames;
            stats.inferTotalMs += elapsed.count();
        }
        catch (const std::exception& e)
        {
            std::cerr << "[" << config.board << "] error: " << e.what() << "\n";
            failed = true;
            return;
        }
    }
}

TTensor TModelWorker::Infer(const cv::Mat& bgr)
{
    const cv::Mat input = PrepareImage(bgr, npu.InputWidth(), npu.InputHeight());
    TTensor det = npu.Run(input);

    // NPU 박스는 letterbox 된 네트워크 입력 기준이라 원본 좌표로 되돌린다
    const TLetterbox lb = ComputeLetterbox(bgr.cols, bgr.rows, npu.InputWidth(), npu.InputHeight());
    const float width = static_cast<float>(bgr.cols);
    const float height = static_cast<float>(bgr.rows);
    const size_t count = det.data.size() / DETECTION_FIELDS;
    for (size_t i = 0; i < count; ++i)
    {
        float* d = &det.data[i * DETECTION_FIELDS];
        d[0] = std::clamp(static_cast<float>((d[0] - lb.left) / lb.ratio), 0.f, width);
        d[1] = std::clamp(static_cast<float>((d[1] - lb.top) / lb.ratio), 0.f, height);
        d[2] = std::clamp(static_cast<float>((d[2] - lb.left) / lb.ratio), 0.f, width);
        d[3] = std::clamp(static_cast<float>((d[3] - lb.top) / lb.ratio), 0.f, height);
    }
    return det;
}
} // namespace KTopst
