cmake_minimum_required(VERSION 3.20)

project(asl_replay LANGUAGES CXX)

option(ASL_ENABLE_SANITIZERS "Enable AddressSanitizer and UndefinedBehaviorSanitizer" OFF)
set(ASL_ONNXRUNTIME_ROOT "" CACHE PATH "Pinned ONNX Runtime distribution; empty disables inference")
option(ASL_BUNDLE_ONNXRUNTIME "Install ONNX Runtime beside the replay executable" OFF)
if(ASL_BUNDLE_ONNXRUNTIME AND NOT ASL_ONNXRUNTIME_ROOT)
    message(FATAL_ERROR "Bundling requires ASL_ONNXRUNTIME_ROOT")
endif()

find_package(PNG REQUIRED)

add_library(asl_replay_core
    src/frame_files.cpp
    src/png_decode.cpp
    src/preprocess.cpp
    src/preprocess_center.cpp
    src/replay_manifest.cpp
    src/sha256.cpp
)
target_include_directories(asl_replay_core PUBLIC include)
target_compile_features(asl_replay_core PUBLIC cxx_std_17)
target_link_libraries(asl_replay_core PUBLIC PNG::PNG)

if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
    target_compile_options(asl_replay_core PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()

if(ASL_ENABLE_SANITIZERS AND CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
    target_compile_options(asl_replay_core PUBLIC -fsanitize=address,undefined -fno-omit-frame-pointer)
    target_link_options(asl_replay_core PUBLIC -fsanitize=address,undefined)
endif()

add_executable(asl-replay src/main.cpp)
target_link_libraries(asl-replay PRIVATE asl_replay_core)
# Version shown by `asl-replay --version`; keep in step with CITATION.cff.
set(ASL_VERSION "1.0.2")
set(ASL_COMMIT "unknown")
find_package(Git QUIET)
if(GIT_FOUND)
    execute_process(COMMAND "${GIT_EXECUTABLE}" rev-parse --short=12 HEAD
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
        OUTPUT_VARIABLE ASL_GIT_COMMIT OUTPUT_STRIP_TRAILING_WHITESPACE
        RESULT_VARIABLE ASL_GIT_RESULT ERROR_QUIET)
    if(ASL_GIT_RESULT EQUAL 0 AND ASL_GIT_COMMIT)
        set(ASL_COMMIT "${ASL_GIT_COMMIT}")
    endif()
endif()
target_compile_definitions(asl-replay PRIVATE
    ASL_VERSION="${ASL_VERSION}" ASL_COMMIT="${ASL_COMMIT}")
if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
    target_compile_options(asl-replay PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()
if(ASL_ONNXRUNTIME_ROOT)
    find_path(ORT_INCLUDE onnxruntime_cxx_api.h PATHS "${ASL_ONNXRUNTIME_ROOT}/include" NO_DEFAULT_PATH REQUIRED)
    find_library(ORT_LIBRARY onnxruntime PATHS "${ASL_ONNXRUNTIME_ROOT}/lib" NO_DEFAULT_PATH REQUIRED)
    target_sources(asl-replay PRIVATE src/inference.cpp)
    target_include_directories(asl-replay SYSTEM PRIVATE "${ORT_INCLUDE}")
    target_link_libraries(asl-replay PRIVATE "${ORT_LIBRARY}")
    target_compile_definitions(asl-replay PRIVATE ASL_HAS_ORT=1)
    if(ASL_BUNDLE_ONNXRUNTIME)
        if(APPLE)
            set(ASL_ORT_INSTALL_RPATH "@loader_path/../lib")
        elseif(CMAKE_SYSTEM_NAME STREQUAL "Linux")
            set(ASL_ORT_INSTALL_RPATH "$ORIGIN/../lib")
        else()
            message(FATAL_ERROR "Bundled ONNX Runtime is supported on Linux and macOS only")
        endif()
        set_target_properties(asl-replay PROPERTIES
            INSTALL_RPATH "${ASL_ORT_INSTALL_RPATH}" INSTALL_RPATH_USE_LINK_PATH FALSE)
        # Retain versioned libraries, SONAME links and the shared provider helper.
        install(DIRECTORY "${ASL_ONNXRUNTIME_ROOT}/lib/" DESTINATION lib
            FILES_MATCHING PATTERN "libonnxruntime*.so*" PATTERN "libonnxruntime*.dylib")
        install(FILES "${ASL_ONNXRUNTIME_ROOT}/LICENSE"
            "${ASL_ONNXRUNTIME_ROOT}/ThirdPartyNotices.txt"
            "${ASL_ONNXRUNTIME_ROOT}/VERSION_NUMBER"
            DESTINATION share/asl-replay/onnxruntime)
    else()
        set_target_properties(asl-replay PROPERTIES INSTALL_RPATH "${ASL_ONNXRUNTIME_ROOT}/lib")
    endif()
endif()

enable_testing()

add_executable(asl_output_lock_tests tests/test_output_lock.cpp)
target_link_libraries(asl_output_lock_tests PRIVATE asl_replay_core)
add_test(NAME output_lock_cleanup COMMAND asl_output_lock_tests "${CMAKE_CURRENT_BINARY_DIR}/output-lock-fixture")

add_executable(asl_replay_manifest_tests tests/test_manifest.cpp)
target_link_libraries(asl_replay_manifest_tests PRIVATE asl_replay_core)
add_test(NAME manifest_contract COMMAND asl_replay_manifest_tests)

add_executable(asl_replay_file_tests tests/test_frame_files.cpp)
target_link_libraries(asl_replay_file_tests PRIVATE asl_replay_core)
add_test(NAME frame_file_identity COMMAND asl_replay_file_tests)

add_executable(asl_replay_png_tests tests/test_png_decode.cpp)
target_link_libraries(asl_replay_png_tests PRIVATE asl_replay_core)
add_test(NAME png_decode COMMAND asl_replay_png_tests)

find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_executable(asl_preprocess_tests tests/test_preprocess.cpp)
target_link_libraries(asl_preprocess_tests PRIVATE asl_replay_core)
add_test(NAME preprocessing_contract COMMAND asl_preprocess_tests)
add_executable(asl_preprocess_center_parity_tests tests/test_preprocess_center_parity.cpp)
target_link_libraries(asl_preprocess_center_parity_tests PRIVATE asl_replay_core)
add_test(NAME preprocessing_center_bitwise_parity COMMAND asl_preprocess_center_parity_tests)
add_executable(asl_preprocess_probe tests/preprocess_probe.cpp)
target_link_libraries(asl_preprocess_probe PRIVATE asl_replay_core)
add_executable(asl_prep_timing tools/prep_timing.cpp)
target_link_libraries(asl_prep_timing PRIVATE asl_replay_core)
add_test(NAME preprocessing_parity COMMAND ${Python3_EXECUTABLE}
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/preprocess_reference.py $<TARGET_FILE:asl_preprocess_probe>)
if(ASL_ONNXRUNTIME_ROOT)
    add_test(NAME usability_workflow COMMAND ${Python3_EXECUTABLE}
        ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_usability.py $<TARGET_FILE:asl-replay>)
    add_test(NAME replay_inference COMMAND ${Python3_EXECUTABLE}
        ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_inference.py $<TARGET_FILE:asl-replay>)
    add_test(NAME model_preprocessing_parity COMMAND ${Python3_EXECUTABLE}
        ${CMAKE_CURRENT_SOURCE_DIR}/tests/preprocess_center_reference.py $<TARGET_FILE:asl_preprocess_probe>)
endif()
add_test(NAME mcap_import COMMAND ${Python3_EXECUTABLE}
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_mcap_adapter.py $<TARGET_FILE:asl-replay>)
# Skipped, not failed, when the optional mcap or Pillow module is missing.
set_tests_properties(mcap_import PROPERTIES SKIP_RETURN_CODE 77)
add_test(NAME paired_statistics COMMAND ${Python3_EXECUTABLE}
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_paired_stats.py)
if(ASL_ONNXRUNTIME_ROOT)
    add_test(NAME paired_benchmark_workflow COMMAND ${Python3_EXECUTABLE}
        ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_paired_benchmark.py $<TARGET_FILE:asl-replay>)
endif()
add_test(NAME speed_claim_rules COMMAND ${Python3_EXECUTABLE}
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_speed_claim_rules.py)
add_test(NAME spatial_adapter_contract COMMAND ${Python3_EXECUTABLE}
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_spatial_adapter.py)
add_test(NAME model_fidelity_contract COMMAND ${Python3_EXECUTABLE}
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_fidelity.py)

install(TARGETS asl-replay RUNTIME DESTINATION bin)
install(PROGRAMS tools/asl-example DESTINATION bin)
install(FILES "${CMAKE_CURRENT_SOURCE_DIR}/../LICENSE" DESTINATION share/asl-replay)
install(FILES tools/example.py tools/compare.py tools/faults.py tools/benchmark.py tools/optimization_probe.py tools/compare_configurations.py
    tools/kitti_adapter.py tools/rerun_adapter.py
    tools/paired_benchmark.py tools/paired_stats.py tools/make_open_workload.py tools/mcap_adapter.py
    tools/fidelity.py tools/quantize_int8.py tools/camera_manifest.py
    DESTINATION share/asl-replay/tools)
install(DIRECTORY examples/synthetic DESTINATION share/asl-replay/examples)
install(FILES tests/fixtures/channel_means.onnx DESTINATION share/asl-replay/tests/fixtures)
add_test(NAME fault_tooling_contract COMMAND ${Python3_EXECUTABLE}
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_faults.py)
add_test(NAME example_acceptance_contract COMMAND ${Python3_EXECUTABLE}
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_example_acceptance.py)
add_test(NAME publication_residue_contract COMMAND ${Python3_EXECUTABLE}
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_publication_boundaries.py)
if(ASL_ONNXRUNTIME_ROOT)
    set(ASL_WORKED_EXAMPLE_PARTS --inference)
endif()
add_test(NAME worked_example COMMAND ${Python3_EXECUTABLE}
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_worked_example.py $<TARGET_FILE:asl-replay>
    ${ASL_WORKED_EXAMPLE_PARTS})
add_test(NAME viewer_snapshot_contract COMMAND ${Python3_EXECUTABLE}
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_viewer_boundary.py)

install(FILES USABILITY.md SPATIAL_ADAPTERS.md INFERENCE.md INSTALLED_RECORDING_WORKFLOW.md
    DESTINATION share/asl-replay/docs)
