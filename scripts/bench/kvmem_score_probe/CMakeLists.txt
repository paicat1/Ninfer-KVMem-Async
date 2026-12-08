cmake_minimum_required(VERSION 3.24)
project(kvmem_score_probe LANGUAGES CXX CUDA)

set(ENGINE_SRC "${CMAKE_CURRENT_SOURCE_DIR}/../../../engine-src/src-tree/fusion-engine-src")

set(CMAKE_CUDA_ARCHITECTURES 120a)
set(CMAKE_CUDA_STANDARD 17)
set(CMAKE_CXX_STANDARD 17)

set(CMAKE_CUDA_FLAGS "${CMAKE_CUDA_FLAGS} -Xcompiler=/utf-8")

add_executable(kvmem_score_probe kvmem_score_probe.cu)

target_include_directories(kvmem_score_probe PRIVATE
    "${ENGINE_SRC}/src"
)

find_package(CUDAToolkit REQUIRED)
target_link_libraries(kvmem_score_probe PRIVATE CUDA::cudart)
