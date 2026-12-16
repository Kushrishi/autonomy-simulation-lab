// OpenCV C++ arms for native/PREP_HEAD_TO_HEAD_PROTOCOL.md, so OpenCV is also
// timed without Python call overhead. Same input and output files as
// prep_timing.cpp. Built by hand, not by CMake (the project does not depend on OpenCV):
//   g++ -O3 -DNDEBUG -std=c++17 prep_timing_opencv.cpp -o asl_prep_timing_opencv \
//       $(pkg-config --cflags --libs opencv4)
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <opencv2/core.hpp>
#include <opencv2/imgproc.hpp>
#include <vector>

namespace {
const double kMean[3] = {0.485, 0.456, 0.406};
const double kStd[3] = {0.229, 0.224, 0.225};

std::vector<float> prepare(const cv::Mat& rgb, bool float_resize) {
    cv::Mat resized;
    if (float_resize) {
        cv::Mat f;
        rgb.convertTo(f, CV_32FC3);
        cv::resize(f, resized, cv::Size(224, 224), 0, 0, cv::INTER_LINEAR);
    } else {
        cv::Mat r;
        cv::resize(rgb, r, cv::Size(224, 224), 0, 0, cv::INTER_LINEAR);
        r.convertTo(resized, CV_32FC3);
    }
    std::vector<float> out(3 * 224 * 224);
    std::vector<cv::Mat> planes;
    for (int c = 0; c < 3; ++c)
        planes.emplace_back(224, 224, CV_32F, out.data() + c * 224 * 224);
    cv::split(resized, planes);
    for (int c = 0; c < 3; ++c)
        planes[c].convertTo(planes[c], CV_32F, 1.0 / (255.0 * kStd[c]), -kMean[c] / kStd[c]);
    return out;
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 7 || (std::strcmp(argv[1], "u8") && std::strcmp(argv[1], "f32"))) {
        std::cerr << "usage: asl_prep_timing_opencv u8|f32 FRAMES WARMUP REPEATS TIMES TENSORS\n";
        return 2;
    }
    cv::setNumThreads(1);
    const bool float_resize = !std::strcmp(argv[1], "f32");
    std::ifstream in(argv[2], std::ios::binary);
    const int warmup = std::atoi(argv[3]);
    const int repeats = std::atoi(argv[4]);
    std::ofstream times(argv[5]);
    std::ofstream tensors(argv[6], std::ios::binary);
    std::uint32_t size[2];
    while (in.read(reinterpret_cast<char*>(size), sizeof size)) {
        cv::Mat rgb(static_cast<int>(size[1]), static_cast<int>(size[0]), CV_8UC3);
        in.read(reinterpret_cast<char*>(rgb.data),
                static_cast<std::streamsize>(std::size_t(size[0]) * size[1] * 3));
        std::vector<float> out;
        for (int i = 0; i < warmup; ++i)
            out = prepare(rgb, float_resize);
        for (int i = 0; i < repeats; ++i) {
            const auto start = std::chrono::steady_clock::now();
            out = prepare(rgb, float_resize);
            const auto stop = std::chrono::steady_clock::now();
            times << std::chrono::duration_cast<std::chrono::nanoseconds>(stop - start).count()
                  << (i + 1 < repeats ? ' ' : '\n');
        }
        tensors.write(reinterpret_cast<const char*>(out.data()),
                      static_cast<std::streamsize>(out.size() * sizeof(float)));
    }
    return 0;
}
