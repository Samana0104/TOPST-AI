#pragma once
#include <atomic>
#include <condition_variable>
#include <deque>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>

#include "TConfig.h"
#include "TNpu.h"
#include "TTensor.h"

namespace cv
{
class Mat;
}

namespace KTopst
{
// 추론 결과를 받는 함수. 작업 스레드에서 불린다
using TResultHandler = std::function<void(const TConfig& cfg, const std::string& frameTopic, const cv::Mat& img,
                                          const TTensor& det, double inferMs)>;

struct TWorkerStats
{
    int frames = 0;
    int dropped = 0; // 처리 전에 같은 카메라의 새 프레임으로 바뀐 수
    double inferTotalMs = 0.0;
};

// 모델 하나(설정 + NPU)를 자기 스레드에서 돌린다. 모델마다 NPU 클러스터가 다르면 모델끼리 동시에 추론한다
// 카메라 토픽마다 최신 프레임 하나만 두고 카메라를 돌아가며 처리한다 (실시간이라 지난 프레임은 버린다)
class TModelWorker final
{
public:
    // 모델은 호출한 스레드에서 NPU 에 올린다 (실패하면 스레드를 만들기 전에 예외)
    TModelWorker(const TConfig& cfg, TResultHandler onResult);
    ~TModelWorker();
    TModelWorker(const TModelWorker&) = delete;
    TModelWorker& operator=(const TModelWorker&) = delete;

    [[nodiscard]] const TConfig& Config() const;
    void Submit(const std::string& frameTopic, std::shared_ptr<const cv::Mat> frame);
    // 지난 호출 이후 통계를 돌려주고 0 으로 되돌린다
    [[nodiscard]] TWorkerStats TakeStats();
    // 추론 중 예외가 나서 스레드가 멈췄는지
    [[nodiscard]] bool Failed() const;

private:
    void Loop();
    // bgr = 원본 프레임. 결과 {N, 6} = x1, y1, x2, y2, score, class (박스는 원본 픽셀 기준)
    [[nodiscard]] TTensor Infer(const cv::Mat& bgr);

    TConfig config;
    TNpu npu;
    TResultHandler onResult;
    mutable std::mutex mutex;
    std::condition_variable frameArrived;
    std::map<std::string, std::shared_ptr<const cv::Mat>> pendingFrames;
    std::deque<std::string> pendingTopics;
    TWorkerStats stats;
    bool stopping = false;
    std::atomic<bool> failed{false};
    std::thread thread; // 다른 멤버가 모두 준비된 뒤 시작하도록 마지막에 둔다
};
} // namespace KTopst
