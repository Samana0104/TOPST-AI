#pragma once
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstddef>
#include <deque>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#include "TConfig.h"
#include "TTensor.h"

namespace cv
{
class Mat;
}

namespace KTopst
{
class TNpu;

// 추론 결과를 받는 함수. 추론 스레드에서 불린다. modelIndex 는 TInferPool 에 준 models 의 순서
using TResultHandler = std::function<void(std::size_t modelIndex, const std::string& frameTopic, const cv::Mat& img,
                                          const TTensor& det, double inferMs)>;

struct TModelStats
{
    int frames = 0;
    int dropped = 0; // 처리 전에 같은 카메라의 새 프레임으로 바뀐 수
    double inferTotalMs = 0.0;
};

// NPU 클러스터마다 추론 스레드 하나를 두고, 각 스레드는 모든 모델을 자기 클러스터에 올린다.
// (모델, 카메라) 작업을 한 대기열에 두고 비어 있는 클러스터가 꺼내 가므로, 한 모델만 켜져도 클러스터가 모두 일한다
// 작업마다 최신 프레임 하나만 둔다 (실시간이라 지난 프레임은 버린다)
class TInferPool final
{
public:
    // 모든 클러스터에 모델을 호출한 스레드에서 올린다 (실패하면 스레드를 만들기 전에 예외)
    TInferPool(const std::vector<TConfig>& models, TResultHandler onResult);
    ~TInferPool();
    TInferPool(const TInferPool&) = delete;
    TInferPool& operator=(const TInferPool&) = delete;

    // 대기 작업이 클러스터 수보다 적어질 때까지 timeout 만큼 기다린다. 자리가 나면 true
    // 호출부는 자리가 날 때만 다음 프레임을 디코딩해, 버려질 프레임을 디코딩하지 않는다
    [[nodiscard]] bool WaitForRoom(std::chrono::milliseconds timeout);
    void Submit(std::size_t modelIndex, const std::string& frameTopic, std::shared_ptr<const cv::Mat> frame);
    // 모델별로 지난 호출 이후 통계를 돌려주고 0 으로 되돌린다
    [[nodiscard]] std::vector<TModelStats> TakeStats();
    // 추론 중 예외가 나서 스레드가 멈췄는지
    [[nodiscard]] bool Failed() const;

private:
    using TJobKey = std::pair<std::size_t, std::string>; // 모델 번호, 영상 토픽

    void Loop(std::vector<std::unique_ptr<TNpu>>& npus);
    void Stop();

    TResultHandler onResult;
    std::size_t maxPendingJobs = 0;
    std::vector<std::vector<std::unique_ptr<TNpu>>> clusters; // [클러스터][모델]
    mutable std::mutex mutex;
    std::condition_variable jobArrived;
    std::condition_variable jobTaken;
    std::map<TJobKey, std::shared_ptr<const cv::Mat>> pendingJobs;
    std::deque<TJobKey> jobOrder;
    std::vector<TModelStats> stats;
    bool stopping = false;
    std::atomic<bool> failed{false};
    std::vector<std::thread> threads;
};
} // namespace KTopst
