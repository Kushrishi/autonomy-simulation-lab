// Times asl-rgb-bilinear-v1 (preprocess_rgb) in process, for the library
// head-to-head in native/PREP_HEAD_TO_HEAD_PROTOCOL.md. Not part of the replay CLI.
//
// Input: a file of frames, each "uint32 width, uint32 height, width*height*3 RGB8 bytes".
// Output: one line per frame with the per-call times in nanoseconds, and the last
// call's float32 tensors, concatenated, in a second file.
#include "asl/preprocess.hpp"
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <vector>

int main(int argc, char** argv) {
    if (argc != 6) {
        std::cerr << "usage: asl_prep_timing FRAMES WARMUP REPEATS TIMES_OUT TENSORS_OUT\n";
        return 2;
    }
    std::ifstream in(argv[1], std::ios::binary);
    const int warmup = std::atoi(argv[2]);
    const int repeats = std::atoi(argv[3]);
    std::ofstream times(argv[4]);
    std::ofstream tensors(argv[5], std::ios::binary);
    std::uint32_t size[2];
    while (in.read(reinterpret_cast<char*>(size), sizeof size)) {
        asl::replay::RgbImage image{size[0], size[1], {}};
        image.pixels.resize(std::size_t(size[0]) * size[1] * 3);
        in.read(reinterpret_cast<char*>(image.pixels.data()),
                static_cast<std::streamsize>(image.pixels.size()));
        std::vector<float> out;
        for (int i = 0; i < warmup; ++i)
            out = asl::replay::preprocess_rgb(image);
        for (int i = 0; i < repeats; ++i) {
            const auto start = std::chrono::steady_clock::now();
            out = asl::replay::preprocess_rgb(image);
            const auto stop = std::chrono::steady_clock::now();
            times << std::chrono::duration_cast<std::chrono::nanoseconds>(stop - start).count()
                  << (i + 1 < repeats ? ' ' : '\n');
        }
        tensors.write(reinterpret_cast<const char*>(out.data()),
                      static_cast<std::streamsize>(out.size() * sizeof(float)));
    }
    return 0;
}
