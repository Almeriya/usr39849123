# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
cmake_minimum_required(VERSION 3.22)
project(SwaraXTAppleCallbackBench VERSION 1.0 LANGUAGES C CXX OBJCXX)

if(NOT APPLE OR NOT IS_DIRECTORY "${SWARAXT_JUCE_DIR}")
    message(FATAL_ERROR "The benchmark requires native macOS and the reviewed JUCE checkout")
endif()
add_subdirectory("${SWARAXT_JUCE_DIR}" JUCE EXCLUDE_FROM_ALL)
juce_add_console_app(SwaraXTAppleCallbackBench PRODUCT_NAME "Swara XT Apple Callback Benchmark")
juce_generate_juce_header(SwaraXTAppleCallbackBench)
target_sources(SwaraXTAppleCallbackBench PRIVATE CallbackBench.cpp)
target_include_directories(SwaraXTAppleCallbackBench PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/../../..")
target_compile_features(SwaraXTAppleCallbackBench PRIVATE cxx_std_17)
target_compile_definitions(SwaraXTAppleCallbackBench PRIVATE
    JUCE_PLUGINHOST_AU=1 JUCE_PLUGINHOST_VST3=1 JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0)
target_compile_options(SwaraXTAppleCallbackBench PRIVATE
    "$<$<COMPILE_LANGUAGE:CXX,OBJCXX>:-fvisibility=hidden;-fvisibility-inlines-hidden>")
find_library(CORE_FOUNDATION CoreFoundation REQUIRED)
target_link_libraries(SwaraXTAppleCallbackBench PRIVATE juce::juce_audio_utils
    juce::juce_recommended_config_flags "${CORE_FOUNDATION}")
