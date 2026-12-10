#include "pre.hpp"

#include <algorithm>
#include <opencv2/imgproc.hpp>

Tensor preprocess(const cv::Mat& bgr, const Config& cfg) {
    const int W = cfg.input_width, H = cfg.input_height;
    cv::Mat img;

    if (cfg.letterbox) {
        const double r = std::min((double)W / bgr.cols, (double)H / bgr.rows);
        const int nw = (int)(bgr.cols * r + 0.5), nh = (int)(bgr.rows * r + 0.5);
        cv::Mat resized;
        cv::resize(bgr, resized, cv::Size(nw, nh), 0, 0, cv::INTER_LINEAR);
        const int left = (W - nw) / 2, top = (H - nh) / 2;
        cv::copyMakeBorder(resized, img, top, H - nh - top, left, W - nw - left,
                           cv::BORDER_CONSTANT, cv::Scalar::all(cfg.pad_value));
    } else {
        cv::resize(bgr, img, cv::Size(W, H), 0, 0, cv::INTER_LINEAR);
    }

    if (cfg.color == "RGB") cv::cvtColor(img, img, cv::COLOR_BGR2RGB);

    const bool nchw = cfg.layout == "NCHW";
    Tensor t;
    t.data.resize((size_t)W * H * 3);
    t.shape = nchw ? std::vector<int64_t>{1, 3, H, W} : std::vector<int64_t>{1, H, W, 3};

    for (int y = 0; y < H; ++y) {
        const auto* row = img.ptr<cv::Vec3b>(y);
        for (int x = 0; x < W; ++x) {
            for (int c = 0; c < 3; ++c) {
                const float v = ((float)row[x][c] * cfg.scale - cfg.mean[c]) / cfg.std[c];
                const size_t idx = nchw ? (size_t)c * H * W + (size_t)y * W + x
                                        : ((size_t)y * W + x) * 3 + c;
                t.data[idx] = v;
            }
        }
    }
    return t;
}
