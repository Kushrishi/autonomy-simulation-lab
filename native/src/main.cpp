#include "asl/frame_files.hpp"
#include "asl/png_decode.hpp"
#include "asl/replay_manifest.hpp"
#ifdef ASL_HAS_ORT
#include "asl/inference.hpp"
#endif

#include <cstdint>
#include <iostream>
#include <ostream>
#include <stdexcept>
#include <string>
#include <map>

namespace {

std::uint64_t parse_positive(const char* value, const char* name) {
    try {
        if (std::string(value).empty() ||
            std::string(value).find_first_not_of("0123456789") != std::string::npos)
            throw std::invalid_argument("invalid");
        std::size_t parsed = 0;
        const auto result = std::stoull(value, &parsed, 10);
        if (parsed != std::string(value).size() || result == 0U) {
            throw std::invalid_argument("invalid");
        }
        return result;
    } catch (const std::exception&) {
        throw std::invalid_argument(std::string(name) + " must be a positive integer");
    }
}

#ifndef ASL_VERSION
#define ASL_VERSION "unknown"
#endif
#ifndef ASL_COMMIT
#define ASL_COMMIT "unknown"
#endif

void usage(std::ostream& out) {
    out << "usage: asl-replay COMMAND [ARGS]\n"
        << "\n"
        << "commands:\n"
        << "  validate-manifest MANIFEST.tsv [MAX_RECORDS]\n"
        << "      Check that a frame manifest is well formed.\n"
        << "  verify-files MANIFEST.tsv [MAX_RECORDS] [MAX_FILE_BYTES]\n"
        << "      Check that every listed frame file exists and matches its SHA-256.\n"
        << "  decode-png IMAGE.png [MAX_PIXELS]\n"
        << "      Decode one PNG frame and report its size.\n";
#ifdef ASL_HAS_ORT
    out << "  run MANIFEST.tsv --model MODEL.onnx --model-sha SHA256 --out RESULTS.jsonl\n"
        << "      [--preprocessing CONTRACT] [--graph-optimization disabled|basic|extended]\n"
        << "      Replay the frames through an ONNX model and write per-frame results.\n";
#else
    out << "\n"
        << "  run is not available: this build has no ONNX Runtime\n"
        << "  (configure with -DASL_ONNXRUNTIME_ROOT=PATH to enable it).\n";
#endif
    out << "\n"
        << "options:\n"
        << "  -h, --help     Show this help.\n"
        << "  -V, --version  Show the version and the commit it was built from.\n";
}

bool is_known_command(const std::string& command) {
    return command == "validate-manifest" || command == "verify-files" || command == "decode-png" ||
           command == "run";
}

} // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        usage(std::cerr);
        return 2;
    }

    const std::string command = argv[1];

    if (argc == 2 && (command == "--help" || command == "-h")) {
        usage(std::cout);
        return 0;
    }
    if (argc == 2 && (command == "--version" || command == "-V")) {
        std::cout << "asl-replay " << ASL_VERSION << " (commit " << ASL_COMMIT << ")\n";
#ifdef ASL_HAS_ORT
        std::cout << "inference: ONNX Runtime\n";
#else
        std::cout << "inference: not built (no ONNX Runtime)\n";
#endif
        return 0;
    }
    if (!is_known_command(command)) {
        std::cerr << "asl-replay: unknown command '" << command << "'\n\n";
        usage(std::cerr);
        return 2;
    }
#ifndef ASL_HAS_ORT
    if (command == "run") {
        std::cerr << "asl-replay: 'run' needs a build with ONNX Runtime "
                     "(configure with -DASL_ONNXRUNTIME_ROOT=PATH)\n";
        return 2;
    }
#endif
    if (argc < 3) {
        std::cerr << "asl-replay: '" << command << "' needs an input file\n\n";
        usage(std::cerr);
        return 2;
    }

    try {
#ifdef ASL_HAS_ORT
        if (command == "run") {
            std::map<std::string, std::string> options;
            for (int i = 3; i < argc; i += 2) {
                const std::string key = argv[i];
                if (key != "--model" && key != "--model-sha" && key != "--out" &&
                    key != "--preprocessing" && key != "--graph-optimization")
                    throw std::invalid_argument("unknown run option: " + key);
                if (i + 1 >= argc || std::string(argv[i + 1]).rfind("--", 0) == 0)
                    throw std::invalid_argument("missing value for " + key);
                if (!options.emplace(key, argv[i + 1]).second)
                    throw std::invalid_argument("duplicate run option: " + key);
            }
            for (const auto& key : {"--model", "--model-sha", "--out"})
                if (!options.count(key))
                    throw std::invalid_argument(std::string("required run option: ") + key);
            asl::replay::run_inference(
                argv[2], options.at("--model"), options.at("--model-sha"), options.at("--out"),
                options.count("--preprocessing") ? options.at("--preprocessing")
                                                 : "asl-rgb-bilinear-v1",
                options.count("--graph-optimization") ? options.at("--graph-optimization")
                                                      : "disabled");
            return 0;
        }
#endif
        if (command == "validate-manifest" && argc <= 4) {
            const auto max_records =
                argc == 4 ? static_cast<std::size_t>(parse_positive(argv[3], "MAX_RECORDS"))
                          : static_cast<std::size_t>(1000000);
            const auto records = asl::replay::load_manifest(argv[2], max_records);
            std::cout << "manifest valid\n";
            std::cout << "frames: " << records.size() << "\n";
            std::cout << "first_timestamp_ns: " << records.front().timestamp_ns << "\n";
            std::cout << "last_timestamp_ns: " << records.back().timestamp_ns << "\n";
            return 0;
        }

        if (command == "verify-files" && argc <= 5) {
            const auto max_records =
                argc >= 4 ? static_cast<std::size_t>(parse_positive(argv[3], "MAX_RECORDS"))
                          : static_cast<std::size_t>(1000000);
            const auto max_file_bytes = argc == 5 ? parse_positive(argv[4], "MAX_FILE_BYTES")
                                                  : static_cast<std::uint64_t>(536870912);

            const auto frames =
                asl::replay::verify_manifest_files(argv[2], max_records, max_file_bytes);
            std::uint64_t total_bytes = 0;
            for (const auto& frame : frames) {
                total_bytes += frame.bytes;
            }
            std::cout << "frame files valid\n";
            std::cout << "frames: " << frames.size() << "\n";
            std::cout << "total_bytes: " << total_bytes << "\n";
            return 0;
        }

        if (command == "decode-png" && argc <= 4) {
            const auto max_pixels = argc == 4 ? parse_positive(argv[3], "MAX_PIXELS")
                                              : static_cast<std::uint64_t>(100000000);
            const auto image = asl::replay::decode_png_rgb8(argv[2], max_pixels);
            std::cout << "PNG valid\n";
            std::cout << "width: " << image.width << "\n";
            std::cout << "height: " << image.height << "\n";
            std::cout << "rgb_bytes: " << image.pixels.size() << "\n";
            return 0;
        }

        std::cerr << "asl-replay: too many arguments for '" << command << "'\n\n";
        usage(std::cerr);
        return 2;
    } catch (const std::exception& error) {
        std::cerr << command << " failed: " << error.what() << "\n";
        return 1;
    }
}
