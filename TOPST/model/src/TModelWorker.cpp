#include "TModelWorker.h"

#include <chrono>
#include <cstddef>
#include <exception>
#include <iostream>
#include <opencv2/core.hpp>
#include <utility>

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
    : model(cfg), onResult(std::move(onResult)), thread(&TModelWorker::Loop, this)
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
    return model.Config();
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
            const TTensor det = model.Run(*frame);
            const std::chrono::duration<double, std::milli> elapsed = std::chrono::steady_clock::now() - t0;
            onResult(model.Config(), frameTopic, *frame, det, elapsed.count());
            std::scoped_lock lock(mutex);
            ++stats.frames;
            stats.inferTotalMs += elapsed.count();
        }
        catch (const std::exception& e)
        {
            std::cerr << "[" << model.Config().board << "] error: " << e.what() << "\n";
            failed = true;
            return;
        }
    }
}
} // namespace KTopst
