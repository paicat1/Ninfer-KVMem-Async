cmake_minimum_required(VERSION 3.24)
project(mmq_tiles LANGUAGES CXX CUDA)

set(ENGINE_SRC "${CMAKE_CURRENT_SOURCE_DIR}/../../../engine-src/src-tree/fusion-engine-src")

set(CMAKE_CUDA_ARCHITECTURES 120a)
set(CMAKE_CUDA_STANDARD 17)
set(CMAKE_CXX_STANDARD 17)

add_executable(mmq_tiles
    mmq_tiles.cu
    "${ENGINE_SRC}/src/ops/linear/gguf/ggml_mmq_iq3_s.cu"
)

target_include_directories(mmq_tiles PRIVATE
    "${ENGINE_SRC}/src"
    "${ENGINE_SRC}/src/ops/linear/gguf"
    "${ENGINE_SRC}/third_party/ggml-quants/include"
    "${ENGINE_SRC}/third_party/ggml-quants/src"
)

find_package(CUDAToolkit REQUIRED)
target_link_libraries(mmq_tiles PRIVATE CUDA::cudart)
