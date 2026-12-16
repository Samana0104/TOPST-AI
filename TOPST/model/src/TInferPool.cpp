#include "TInferPool.h"

#include <algorithm>
#include <chrono>
#include <exception>
#include <iostream>
#include <opencv2/core.hpp>

#include "TNpu.h"
#include "TProcess.h"

namespace KTopst
{
namespace
{
constexpr int NPU_CLUSTERS = 2;                // AI-G 의 /dev/npu0, /dev/npu1
constexpr std::size_t MAX_PENDING_TOPICS = 16; // TMqttClient 와 같은 카메라 수 상한
// condition_variable::wait() 는 D3-G libstdc++ 의 GLIBCXX_3.4.30 로 링크돼 AI-G(3.4.29 까지)에서 실행이 안 된다.
// wait_for 는 예전 심볼로 링크되어 이 간격으로 깨어나 다시 기다린다
constexpr std::chrono::milliseconds IDLE_WAIT{500};

// bgr = 원본 프레임. 결과 {N, 6} = x1, y1, x2, y2, score, class (박스는 원본 픽셀 기준)
TTensor Infer(TNpu& npu, const cv::Mat& bgr)
{
    const cv::Mat input = PrepareImage(bgr, npu.InputWidth(), npu.InputHeight());
    TTensor det = npu.Run(input);

    // NPU 박스는 letterbox 된 네트워크 입력 기준이라 원본 좌표로 되돌린다
    const TLetterbox lb = ComputeLetterbox(bgr.cols, bgr.rows, npu.InputWidth(), npu.InputHeight());
    const float width = static_cast<float>(bgr.cols);
    const float height = static_cast<float>(bgr.rows);
    const std::size_t count = det.data.size() / DETECTION_FIELDS;
    for (std::size_t i = 0; i < count; ++i)
    {
        float* d = &det.data[i * DETECTION_FIELDS];
        d[0] = std::clamp(static_cast<float>((d[0] - lb.left) / lb.ratio), 0.f, width);
        d[1] = std::clamp(static_cast<float>((d[1] - lb.top) / lb.ratio), 0.f, height);
        d[2] = std::clamp(static_cast<float>((d[2] - lb.left) / lb.ratio), 0.f, width);
        d[3] = std::clamp(static_cast<float>((d[3] - lb.top) / lb.ratio), 0.f, height);
    }
    return det;
}
} // namespace

TInferPool::TInferPool(const std::vector<TConfig>& models, TResultHandler onResult)
    : onResult(std::move(onResult)), maxPendingJobs(MAX_PENDING_TOPICS * models.size()), stats(models.size())
{
    clusters.resize(NPU_CLUSTERS);
    for (int cluster = 0; cluster < NPU_CLUSTERS; ++cluster)
    {
        for (const TConfig& cfg : models)
        {
            clusters[cluster].push_back(std::make_unique<TNpu>(cfg, cluster));
        }
    }
    try
    {
        for (std::vector<std::unique_ptr<TNpu>>& npus : clusters)
        {
            threads.emplace_back(&TInferPool::Loop, this, std::ref(npus));
        }
    }
    catch (...)
    {
        // 이미 시작한 스레드를 멈추지 않으면 std::thread 소멸자가 terminate 한다
        Stop();
        throw;
    }
}

TInferPool::~TInferPool()
{
    Stop();
}

void TInferPool::Stop()
{
    {
        std::scoped_lock lock(mutex);
        stopping = true;
    }
    jobArrived.notify_all();
    jobTaken.notify_all();
    for (std::thread& thread : threads)
    {
        thread.join();
    }
    threads.clear();
}

bool TInferPool::WaitForRoom(const std::chrono::milliseconds timeout)
{
    std::unique_lock<std::mutex> lock(mutex);
    const bool room =
        jobTaken.wait_for(lock, timeout, [this] { return stopping || pendingJobs.size() < clusters.size(); });
    return room;
}

void TInferPool::Submit(const std::size_t modelIndex, const std::string& frameTopic,
                        std::shared_ptr<const cv::Mat> frame)
{
    {
        std::scoped_lock lock(mutex);
        TJobKey key(modelIndex, frameTopic);
        const auto pending = pendingJobs.find(key);
        if (pending != pendingJobs.end())
        {
            pending->second = std::move(frame);
            ++stats[modelIndex].dropped;
        }
        else if (pendingJobs.size() >= maxPendingJobs)
        {
            ++stats[modelIndex].dropped;
            return;
        }
        else
        {
            pendingJobs.emplace(key, std::move(frame));
            jobOrder.push_back(std::move(key));
        }
    }
    jobArrived.notify_one();
}

std::vector<TModelStats> TInferPool::TakeStats()
{
    std::scoped_lock lock(mutex);
    std::vector<TModelStats> taken(stats.size());
    taken.swap(stats);
    return taken;
}

bool TInferPool::Failed() const
{
    return failed;
}

void TInferPool::Loop(std::vector<std::unique_ptr<TNpu>>& npus)
{
    while (true)
    {
        TJobKey key;
        std::shared_ptr<const cv::Mat> frame;
        {
            std::unique_lock<std::mutex> lock(mutex);
            while (!jobArrived.wait_for(lock, IDLE_WAIT, [this] { return stopping || !jobOrder.empty(); }))
            {
            }
            if (stopping)
            {
                return;
            }
            key = std::move(jobOrder.front());
            jobOrder.pop_front();
            const auto pending = pendingJobs.find(key);
            frame = std::move(pending->second);
            pendingJobs.erase(pending);
        }
        jobTaken.notify_one();

        // 스레드 밖으로 예외가 나가면 프로그램이 바로 죽는다. 표시만 하고 TMqttClient::Run 이 종료시킨다
        try
        {
            const std::chrono::steady_clock::time_point t0 = std::chrono::steady_clock::now();
            const TTensor det = Infer(*npus[key.first], *frame);
            const std::chrono::duration<double, std::milli> elapsed = std::chrono::steady_clock::now() - t0;
            onResult(key.first, key.second, *frame, det, elapsed.count());
            std::scoped_lock lock(mutex);
            ++stats[key.first].frames;
            stats[key.first].inferTotalMs += elapsed.count();
        }
        catch (const std::exception& e)
        {
            std::cerr << "[infer] error: " << e.what() << "\n";
            failed = true;
            return;
        }
    }
}
} // namespace KTopst
