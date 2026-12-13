#include "asl/preprocess.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace asl::replay {
namespace {
struct Kernel {
    std::size_t start;
    std::vector<int> coefficients;
};
// Pillow RGB8 bilinear coefficients for one output index; identical arithmetic
// to building the whole table, but only for outputs that survive the crop.
Kernel kernel_at(std::uint32_t in, std::uint32_t out, std::uint32_t x) {
    constexpr double precision = 4194304.0; // Pillow RGB8 22-bit coefficients
    const double scale = double(in) / out, filter_scale = std::max(scale, 1.0);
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
    return k;
}
std::vector<Kernel> crop_kernels(std::uint32_t in, std::uint32_t out, std::uint32_t first,
                                 std::uint32_t count) {
    std::vector<Kernel> result;
    result.reserve(count);
    for (std::uint32_t x = first; x < first + count; ++x)
        result.push_back(kernel_at(in, out, x));
    return result;
}
std::uint8_t clamp8(std::int64_t sum) {
    return std::uint8_t(std::clamp<std::int64_t>(sum >> 22, 0, 255));
}
} // namespace

std::vector<float> preprocess_imagenet_center(const RgbImage& image) {
    if (!image.width || !image.height ||
        image.pixels.size() != std::uint64_t(image.width) * image.height * 3)
        throw std::invalid_argument("invalid RGB8 input");
    const double ratio = 256.0 / std::min(image.width, image.height);
    const double rw = std::nearbyint(ratio * image.width),
                 rh = std::nearbyint(ratio * image.height);
    if (rw * rh > 1000000 || rw * image.height > 1000000)
        throw std::invalid_argument("bounded center-resize allocation exceeded");
    const auto width = std::uint32_t(rw), height = std::uint32_t(rh);
    constexpr std::uint32_t crop = 224;
    const auto left = width / 2 - crop / 2, top = height / 2 - crop / 2;
    // Separable filtering is local. Compute only the crop's columns, only the
    // source rows its vertical kernels read, and only the crop's rows, with
    // identical coefficients, rounding and summation order.
    const auto horizontal = crop_kernels(image.width, width, left, crop);
    const auto vertical = crop_kernels(image.height, height, top, crop);
    std::size_t first_row = image.height, last_row = 0;
    for (const auto& k : vertical) {
        if (k.coefficients.empty())
            continue;
        first_row = std::min(first_row, k.start);
        last_row = std::max(last_row, k.start + k.coefficients.size());
    }
    if (first_row >= last_row) {
        first_row = 0;
        last_row = 0;
    }
    std::vector<std::uint8_t> rows((last_row - first_row) * crop * 3);
    for (std::size_t y = first_row; y < last_row; ++y) {
        const auto* source = image.pixels.data() + y * image.width * 3;
        auto* target = rows.data() + (y - first_row) * crop * 3;
        for (std::uint32_t x = 0; x < crop; ++x) {
            const auto& k = horizontal[x];
            const auto* in = source + k.start * 3;
            for (std::uint32_t c = 0; c < 3; ++c) {
                std::int64_t sum = 1 << 21;
                for (std::size_t i = 0; i < k.coefficients.size(); ++i)
                    sum += std::int64_t(in[i * 3 + c]) * k.coefficients[i];
                target[x * 3 + c] = clamp8(sum);
            }
        }
    }
    // asl-imagenet-center-v1 normalizes the 224x224 crop through an identity
    // bilinear resize, which reduces exactly to (v / 255 - mean) / std.
    constexpr double mean[] = {0.485, 0.456, 0.406};
    constexpr double stddev[] = {0.229, 0.224, 0.225};
    std::array<std::array<float, 256>, 3> lut{};
    for (std::size_t c = 0; c < 3; ++c)
        for (std::size_t v = 0; v < 256; ++v)
            lut[c][v] = static_cast<float>((double(v) / 255.0 - mean[c]) / stddev[c]);
    constexpr std::size_t plane = std::size_t(crop) * crop;
    std::vector<float> out(plane * 3);
    for (std::uint32_t y = 0; y < crop; ++y) {
        const auto& k = vertical[y];
        for (std::uint32_t x = 0; x < crop; ++x)
            for (std::uint32_t c = 0; c < 3; ++c) {
                std::int64_t sum = 1 << 21;
                for (std::size_t i = 0; i < k.coefficients.size(); ++i)
                    sum += std::int64_t(rows[((k.start + i - first_row) * crop + x) * 3 + c]) *
                           k.coefficients[i];
                out[c * plane + std::size_t(y) * crop + x] = lut[c][clamp8(sum)];
            }
    }
    return out;
}
} // namespace asl::replay
