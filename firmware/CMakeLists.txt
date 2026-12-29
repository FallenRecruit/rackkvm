cmake_minimum_required(VERSION 3.13)

# Needs PICO_SDK_PATH in the environment, or -DPICO_SDK_PATH=...
if(NOT PICO_SDK_PATH)
    set(PICO_SDK_PATH $ENV{PICO_SDK_PATH})
endif()
include(${PICO_SDK_PATH}/external/pico_sdk_import.cmake)

project(multikvm_pico C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

add_executable(multikvm_pico
    src/main.c
    src/proto.c
    src/usb_descriptors.c
)
target_include_directories(multikvm_pico PRIVATE src)
target_compile_options(multikvm_pico PRIVATE -Wall -Wextra)
target_link_libraries(multikvm_pico
    pico_stdlib
    pico_unique_id
    hardware_uart
    hardware_watchdog
    tinyusb_device
)
pico_add_extra_outputs(multikvm_pico)
