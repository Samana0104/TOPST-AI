cmake_minimum_required(VERSION 3.16)
project(topst_infer CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

# ---- OpenCV ----
find_package(OpenCV REQUIRED COMPONENTS core imgproc imgcodecs)

# ---- onnxruntime (D3-G CPU 백엔드) ----
# 미리 빌드된 패키지(onnxruntime-linux-aarch64-*.tgz)를 풀고 경로 지정:
#   cmake -B build -DONNXRUNTIME_ROOT=/path/to/onnxruntime-linux-aarch64-x.y.z
set(ONNXRUNTIME_ROOT "" CACHE PATH "onnxruntime 설치 경로 (include/, lib/ 포함)")
find_path(ONNXRUNTIME_INCLUDE_DIR onnxruntime_cxx_api.h
  HINTS ${ONNXRUNTIME_ROOT}/include
  PATH_SUFFIXES onnxruntime onnxruntime/core/session)
find_library(ONNXRUNTIME_LIB onnxruntime HINTS ${ONNXRUNTIME_ROOT}/lib)
if(NOT ONNXRUNTIME_INCLUDE_DIR OR NOT ONNXRUNTIME_LIB)
  message(FATAL_ERROR "onnxruntime 을 못 찾음: -DONNXRUNTIME_ROOT=<경로> 지정")
endif()

# 모듈 폴더마다 inc/(헤더) + src/(구현)
set(TOPST_MODULES common config pre post backend)

set(TOPST_SOURCES main.cpp)
set(TOPST_INCLUDES)
foreach(m ${TOPST_MODULES})
  list(APPEND TOPST_INCLUDES ${CMAKE_CURRENT_SOURCE_DIR}/${m}/inc)
  file(GLOB m_src CONFIGURE_DEPENDS ${m}/src/*.cpp)
  list(APPEND TOPST_SOURCES ${m_src})
endforeach()

add_executable(topst ${TOPST_SOURCES})
target_include_directories(topst PRIVATE ${TOPST_INCLUDES} ${ONNXRUNTIME_INCLUDE_DIR})
target_link_libraries(topst PRIVATE ${OpenCV_LIBS} ${ONNXRUNTIME_LIB})

# 실행 시 libonnxruntime.so 를 찾도록 rpath 설정
get_filename_component(ONNXRUNTIME_LIB_DIR ${ONNXRUNTIME_LIB} DIRECTORY)
set_target_properties(topst PROPERTIES BUILD_RPATH ${ONNXRUNTIME_LIB_DIR})

# 구버전 GCC(<9)는 std::filesystem 별도 링크 필요
if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU" AND CMAKE_CXX_COMPILER_VERSION VERSION_LESS 9)
  target_link_libraries(topst PRIVATE stdc++fs)
endif()

# ---- NPU (AI-G) ----
option(TOPST_WITH_NPU "AI-G NPU SDK 연동" OFF)
if(TOPST_WITH_NPU)
  # TODO: NPU SDK include/lib 연결
  # target_include_directories(topst PRIVATE <SDK>/include)
  # target_link_libraries(topst PRIVATE <SDK lib>)
endif()
