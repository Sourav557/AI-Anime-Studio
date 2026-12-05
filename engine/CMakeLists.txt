cmake_minimum_required(VERSION 3.20)
project(anime_engine LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(anime_timeline STATIC src/timeline.cpp)
target_include_directories(anime_timeline PUBLIC src)

add_executable(timeline_test tests/timeline_test.cpp)
target_link_libraries(timeline_test PRIVATE anime_timeline)

enable_testing()
add_test(NAME timeline_test COMMAND timeline_test)
