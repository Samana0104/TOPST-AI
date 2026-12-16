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

# ---- nlohmann/json (헤더 하나, 결과 JSON 작성) ----
set(NLOHMANN_JSON_INCLUDE_DIR "" CACHE PATH "nlohmann/json.hpp 가 든 폴더 (TOPST/Makefile 이 third_party 로 받는다)")
if(NOT EXISTS ${NLOHMANN_JSON_INCLUDE_DIR}/nlohmann/json.hpp)
  message(FATAL_ERROR "nlohmann/json.hpp 를 못 찾음: make build 로 빌드하거나 -DNLOHMANN_JSON_INCLUDE_DIR=<경로> 지정")
endif()

# ---- AI-G 용 빌드 (D3-G 에서 빌드해 AI-G 로 복사) ----
# 두 보드는 aarch64·glibc 2.35·gcc 11 로 같지만 OpenCV .so 이름이 다르다 (D3-G 4.5.4 / AI-G 4.5.5 = .so.405).
# AI-G 에서 가져온 .so 로 링크해 AI-G 에서 그대로 돌게 한다. 헤더는 D3-G 의 4.5.x 를 쓴다.
set(AIG_LIB_DIR "" CACHE PATH "AI-G 에서 가져온 .so 폴더. 지정하면 AI-G 용으로 링크")
set(AIG_OPENCV_SRC "" CACHE PATH "AI-G 와 같은 버전(4.5.5) OpenCV 소스 폴더. 헤더만 쓴다")
if(AIG_LIB_DIR)
  set(OpenCV_LIBS
    ${AIG_LIB_DIR}/libopencv_core.so.405
    ${AIG_LIB_DIR}/libopencv_imgproc.so.405
    ${AIG_LIB_DIR}/libopencv_imgcodecs.so.405)
endif()

# 모듈 폴더마다 inc/(헤더) + src/(구현)
set(TOPST_MODULES common config pre post backend mqtt)

set(TOPST_SOURCES main.cpp)
set(TOPST_INCLUDES)
foreach(m ${TOPST_MODULES})
  list(APPEND TOPST_INCLUDES ${CMAKE_CURRENT_SOURCE_DIR}/${m}/inc)
  file(GLOB m_src CONFIGURE_DEPENDS ${m}/src/*.cpp)
  list(APPEND TOPST_SOURCES ${m_src})
endforeach()

add_executable(topst ${TOPST_SOURCES})
# OpenCV_INCLUDE_DIRS: AIG_LIB_DIR 로 OpenCV_LIBS 를 .so 경로로 바꾸면 헤더 경로가 따라오지 않아서 직접 넣는다
target_include_directories(topst PRIVATE ${TOPST_INCLUDES} ${OpenCV_INCLUDE_DIRS} ${ONNXRUNTIME_INCLUDE_DIR} ${NLOHMANN_JSON_INCLUDE_DIR})
target_link_libraries(topst PRIVATE ${OpenCV_LIBS} ${ONNXRUNTIME_LIB})

# 실행 시 libonnxruntime.so 를 찾도록 rpath 설정
if(AIG_LIB_DIR)
  # AI-G: 실행 파일 옆(bin/)의 libonnxruntime.so.1 을 쓴다. OpenCV 의 하위 의존성(libjpeg.so.62 등)은 링크 때만 AI-G 것을 본다
  target_link_options(topst PRIVATE "LINKER:-rpath-link,${AIG_LIB_DIR}")
  # 4.5.5 는 Point_/Size_/Rect_ 를 값으로 넘기고 4.5.4 헤더는 참조로 넘겨서, D3-G 헤더로는 cv::resize(dsize) 가 깨진다.
  # AI-G 와 같은 버전의 소스 헤더를 앞에 둔다. (빌드 때 생기는 opencv_modules.hpp 등은 D3-G 것을 쓴다)
  if(NOT AIG_OPENCV_SRC)
    message(FATAL_ERROR "AIG_LIB_DIR 를 쓰면 AIG_OPENCV_SRC(AI-G 와 같은 버전 OpenCV 소스) 도 지정")
  endif()
  target_include_directories(topst BEFORE PRIVATE
    ${AIG_OPENCV_SRC}/modules/core/include
    ${AIG_OPENCV_SRC}/modules/imgproc/include
    ${AIG_OPENCV_SRC}/modules/imgcodecs/include)
  set_target_properties(topst PROPERTIES BUILD_RPATH "\$ORIGIN")
else()
  get_filename_component(ONNXRUNTIME_LIB_DIR ${ONNXRUNTIME_LIB} DIRECTORY)
  set_target_properties(topst PROPERTIES BUILD_RPATH ${ONNXRUNTIME_LIB_DIR})
endif()

# 구버전 GCC(<9)는 std::filesystem 별도 링크 필요
if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU" AND CMAKE_CXX_COMPILER_VERSION VERSION_LESS 9)
  target_link_libraries(topst PRIVATE stdc++fs)
endif()

# ---- NPU (AI-G) ----
# 헤더: github.com/topst-development/libtc-ndnpu 의 lib/include. 라이브러리: AI-G 의 /usr/lib/libtcndnpu.so.1
option(TOPST_WITH_NPU "AI-G NPU 연동 (AIG_LIB_DIR 필요)" OFF)
set(NPU_INCLUDE_DIR "" CACHE PATH "libtc-ndnpu 헤더 폴더 (npu_api.h)")
if(TOPST_WITH_NPU)
  if(NOT AIG_LIB_DIR OR NOT EXISTS ${NPU_INCLUDE_DIR}/npu_api.h)
    message(FATAL_ERROR "TOPST_WITH_NPU 는 AIG_LIB_DIR 와 NPU_INCLUDE_DIR(npu_api.h) 가 필요")
  endif()
  target_compile_definitions(topst PRIVATE TOPST_WITH_NPU)
  target_include_directories(topst PRIVATE ${NPU_INCLUDE_DIR})
  target_link_libraries(topst PRIVATE ${AIG_LIB_DIR}/libtcndnpu.so.1)
endif()

# ---- MQTT (AI-G 상주 모드) ----
# AI-G 에는 MQTT 라이브러리가 없어서 libmosquitto 를 정적 라이브러리로 빌드해 실행 파일에 넣는다 (TOPST/Makefile)
option(TOPST_WITH_MQTT "libmosquitto 로 MQTT 상주 모드 (--mqtt)" OFF)
set(MOSQUITTO_ROOT "" CACHE PATH "libmosquitto 소스 폴더 (include/, build/lib/libmosquitto_static.a)")
if(TOPST_WITH_MQTT)
  set(MOSQUITTO_LIB ${MOSQUITTO_ROOT}/build/lib/libmosquitto_static.a)
  if(NOT EXISTS ${MOSQUITTO_ROOT}/include/mosquitto.h OR NOT EXISTS ${MOSQUITTO_LIB})
    message(FATAL_ERROR "TOPST_WITH_MQTT 는 MOSQUITTO_ROOT 에 include/mosquitto.h 와 빌드된 ${MOSQUITTO_LIB} 가 필요")
  endif()
  find_package(Threads REQUIRED)
  target_compile_definitions(topst PRIVATE TOPST_WITH_MQTT)
  target_include_directories(topst PRIVATE ${MOSQUITTO_ROOT}/include)
  target_link_libraries(topst PRIVATE ${MOSQUITTO_LIB} Threads::Threads)
endif()
