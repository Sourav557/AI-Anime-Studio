cmake_minimum_required(VERSION 3.20)
project(anime_engine LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(anime_timeline STATIC src/timeline.cpp)
target_include_directories(anime_timeline PUBLIC src)

add_library(anime_audio STATIC src/audio_mixer.cpp src/audio_output.cpp src/audio_loader.cpp src/playback_clock.cpp)
target_include_directories(anime_audio PUBLIC src)
target_link_libraries(anime_audio PUBLIC ole32 winmm uuid)

add_executable(timeline_test tests/timeline_test.cpp)
target_link_libraries(timeline_test PRIVATE anime_timeline)

add_executable(audio_test tests/audio_test.cpp)
target_link_libraries(audio_test PRIVATE anime_audio)

add_executable(audio_output_test tests/audio_output_test.cpp)
target_link_libraries(audio_output_test PRIVATE anime_audio)

enable_testing()
add_test(NAME timeline_test COMMAND timeline_test)
add_test(NAME audio_test COMMAND audio_test)
add_test(NAME audio_output_test COMMAND audio_output_test)

