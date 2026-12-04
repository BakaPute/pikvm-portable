cmake_minimum_required(VERSION 3.20)
set(PICO_BOARD waveshare_rp2040_zero CACHE STRING "Target board")
set(PICO_NO_PICOTOOL 1)
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(portable_rp2040 C CXX ASM)
pico_sdk_init()
find_package(Python3 REQUIRED COMPONENTS Interpreter)

option(PORTABLE_MAX17048 "Enable MAX17048 on the shared I2C bus" OFF)
set(PORTABLE_I2C_HZ 100000 CACHE STRING "I2C bus frequency")
set(PORTABLE_FAN_HZ 250 CACHE STRING "Supply PWM frequency for the bench fan")
if(NOT PORTABLE_I2C_HZ MATCHES "^(100000|400000)$")
    message(FATAL_ERROR "I2C supports 100000 or 400000 Hz")
endif()
foreach(target portable-rev-c portable-bench)
    add_executable(${target} main.c peripherals.c screen.c ../common/wire.c ../common/control.c)
    target_include_directories(${target} PRIVATE ../common)
    target_compile_options(${target} PRIVATE -Wall -Wextra -Werror)
    target_compile_definitions(${target} PRIVATE PORTABLE_MAX17048=$<BOOL:${PORTABLE_MAX17048}>
        PORTABLE_I2C_HZ=${PORTABLE_I2C_HZ} PORTABLE_FAN_HZ=${PORTABLE_FAN_HZ} PICO_STACK_SIZE=0x1000)
    target_link_libraries(${target} PRIVATE pico_stdlib pico_rand pico_flash hardware_flash
        hardware_clocks hardware_i2c hardware_pwm hardware_uart)
    pico_set_linker_script(${target} ${CMAKE_CURRENT_BINARY_DIR}/portable.ld)
    pico_enable_stdio_usb(${target} 0)
    pico_enable_stdio_uart(${target} 0)
    pico_add_bin_output(${target})
    add_custom_command(TARGET ${target} POST_BUILD
        COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/uf2.py
            ${CMAKE_CURRENT_BINARY_DIR}/${target}.bin ${CMAKE_CURRENT_BINARY_DIR}/${target}.uf2
        BYPRODUCTS ${CMAKE_CURRENT_BINARY_DIR}/${target}.uf2)
endforeach()
target_compile_definitions(portable-bench PRIVATE PORTABLE_BENCH=1)

# Reserve the final 8 KiB for the two settings sectors.
file(READ ${PICO_SDK_PATH}/src/rp2_common/pico_crt0/rp2040/memmap_default.ld linker_script)
string(REPLACE "INCLUDE \"pico_flash_region.ld\"" "FLASH(rx) : ORIGIN = 0x10000000, LENGTH = 2088960"
    linker_script "${linker_script}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/portable.ld "${linker_script}")
