// Bitwise equivalence of asl-imagenet-center-v1 against the previous
// crop-aware implementation (PR #39), kept verbatim below as the reference.
#include "asl/preprocess.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <random>
#include <stdexcept>
#include <utility>
#include <vector>

namespace {
using asl::replay::RgbImage;
struct Kernel {
    std::size_t start;
    std::vector<int> coefficients;
};
std::vector<Kernel> kernels(std::uint32_t in, std::uint32_t out) {
    constexpr double precision = 4194304.0; // Pillow RGB8 22-bit coefficients
    const double scale = double(in) / out, filter_scale = std::max(scale, 1.0);
    std::vector<Kernel> result;
    for (std::uint32_t x = 0; x < out; ++x) {
        const double center = (x + .5) * scale;
        const auto start = std::max(0, int(center - filter_scale + .5));
        const auto end = std::min(int(in), int(center + filter_scale + .5));
        std::vector<double> weights;
        double sum = 0;
        for (int i = start; i < end; ++i) {
            const double w = std::max(0.0, 1 - std::abs((i - center + .5) / filter_scale));
            weights.push_back(w);
            sum += w;
        }
        Kernel k{std::size_t(start), {}};
        for (double w : weights)
            k.coefficients.push_back(int(w / sum * precision + .5));
        result.push_back(std::move(k));
    }
    return result;
}
RgbImage resize_crop(const RgbImage& source, std::uint32_t width, std::uint32_t height) {
    constexpr std::uint32_t crop_size = 224;
    const auto left = width / 2 - crop_size / 2, top = height / 2 - crop_size / 2;
    const auto horizontal = kernels(source.width, width), vertical = kernels(source.height, height);
    RgbImage intermediate{crop_size, source.height,
                          std::vector<std::uint8_t>(std::size_t(crop_size) * source.height * 3)};
    for (std::uint32_t y = 0; y < source.height; ++y)
        for (std::uint32_t x = 0; x < crop_size; ++x)
            for (std::uint32_t c = 0; c < 3; ++c) {
                std::int64_t sum = 1 << 21;
                const auto& k = horizontal[x + left];
                for (std::size_t i = 0; i < k.coefficients.size(); ++i)
                    sum +=
                        std::int64_t(
                            source.pixels[(std::size_t(y) * source.width + k.start + i) * 3 + c]) *
                        k.coefficients[i];
                intermediate.pixels[(std::size_t(y) * crop_size + x) * 3 + c] =
                    std::uint8_t(std::clamp<std::int64_t>(sum >> 22, 0, 255));
            }
    RgbImage result{crop_size, crop_size,
                    std::vector<std::uint8_t>(std::size_t(crop_size) * crop_size * 3)};
    for (std::uint32_t y = 0; y < crop_size; ++y)
        for (std::uint32_t x = 0; x < crop_size; ++x)
            for (std::uint32_t c = 0; c < 3; ++c) {
                std::int64_t sum = 1 << 21;
                const auto& k = vertical[y + top];
                for (std::size_t i = 0; i < k.coefficients.size(); ++i)
                    sum +=
                        std::int64_t(intermediate.pixels[((k.start + i) * crop_size + x) * 3 + c]) *
                        k.coefficients[i];
                result.pixels[(std::size_t(y) * crop_size + x) * 3 + c] =
                    std::uint8_t(std::clamp<std::int64_t>(sum >> 22, 0, 255));
            }
    return result;
}

std::vector<float> reference_v1(const RgbImage& image) {
    if (!image.width || !image.height ||
        image.pixels.size() != std::uint64_t(image.width) * image.height * 3)
        throw std::invalid_argument("invalid RGB8 input");
    const double ratio = 256.0 / std::min(image.width, image.height);
    const double rw = std::nearbyint(ratio * image.width),
                 rh = std::nearbyint(ratio * image.height);
    if (rw * rh > 1000000 || rw * image.height > 1000000)
        throw std::invalid_argument("bounded center-resize allocation exceeded");
    const auto width = std::uint32_t(rw), height = std::uint32_t(rh);
    // Separable filtering is local: compute only columns/rows that survive
    // the center crop, with identical coefficients, rounding and summation order.
    auto crop = resize_crop(image, width, height);
    return asl::replay::preprocess_rgb(crop); // identity resize; preserved v1 normalization
}
} // namespace

int main() {
    std::vector<std::pair<std::uint32_t, std::uint32_t>> shapes{
        {1, 1},     {2, 2},      {5, 3},      {3, 5},      {7, 1},      {1, 7},
        {224, 224}, {256, 256},  {301, 257},  {257, 301},  {1242, 375}, {375, 1242},
        {641, 479}, {1280, 720}, {720, 1280}, {1920, 1080}};
    std::mt19937 rng(20261213);
    for (int i = 0; i < 24; ++i)
        shapes.emplace_back(1 + rng() % 1400, 1 + rng() % 900);
    std::size_t compared = 0;
    for (const auto& [w, h] : shapes) {
        if (std::uint64_t(w) * h * 3 > 30000000)
            continue;
        for (int pattern = 0; pattern < 3; ++pattern) {
            RgbImage image{w, h, std::vector<std::uint8_t>(std::size_t(w) * h * 3)};
            for (std::size_t i = 0; i < image.pixels.size(); ++i)
                image.pixels[i] = pattern == 0   ? std::uint8_t(rng())
                                  : pattern == 1 ? std::uint8_t((i * 73 + i / 3 * 17) % 256)
                                                 : std::uint8_t((i % 2) * 255);
            bool reference_threw = false, current_threw = false;
            std::vector<float> expected, actual;
            try {
                expected = reference_v1(image);
            } catch (const std::invalid_argument&) {
                reference_threw = true;
            }
            try {
                actual = asl::replay::preprocess_imagenet_center(image);
            } catch (const std::invalid_argument&) {
                current_threw = true;
            }
            if (reference_threw != current_threw) {
                std::cerr << "rejection mismatch at " << w << "x" << h << "\n";
                return 1;
            }
            if (reference_threw)
                continue;
            if (expected.size() != actual.size() ||
                std::memcmp(expected.data(), actual.data(), expected.size() * sizeof(float))) {
                std::cerr << "bitwise mismatch at " << w << "x" << h << " pattern " << pattern
                          << "\n";
                return 1;
            }
            ++compared;
        }
    }
    std::cout << "center preprocessing bitwise-equal to the PR #39 reference on " << compared
              << " images\n";
}
