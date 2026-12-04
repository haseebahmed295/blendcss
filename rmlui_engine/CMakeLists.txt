cmake_minimum_required(VERSION 3.16)

project(rmlui_engine LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

include(FetchContent)

# 1. Fetch and configure pybind11
message(STATUS "Fetching pybind11...")
FetchContent_Declare(
    pybind11
    GIT_REPOSITORY https://github.com/pybind/pybind11.git
    GIT_TAG        v2.13.6
)
FetchContent_MakeAvailable(pybind11)

# 2. Fetch Brotli decoder and configure FreeType (enables WOFF2 font support)
message(STATUS "Fetching Brotli decoder for FreeType WOFF2 support...")
FetchContent_Declare(
    brotli
    GIT_REPOSITORY https://github.com/google/brotli.git
    GIT_TAG        v1.1.0
    GIT_SHALLOW    TRUE
    SOURCE_SUBDIR  "c/include"
)
FetchContent_MakeAvailable(brotli)

file(GLOB BROTLI_COMMON_SRCS "${brotli_SOURCE_DIR}/c/common/*.c")
file(GLOB BROTLI_DEC_SRCS "${brotli_SOURCE_DIR}/c/dec/*.c")
add_library(brotlidec_obj OBJECT ${BROTLI_COMMON_SRCS} ${BROTLI_DEC_SRCS})
target_include_directories(brotlidec_obj PUBLIC "${brotli_SOURCE_DIR}/c/include")
set_target_properties(brotlidec_obj PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED ON)

message(STATUS "Configuring FreeType...")
set(FT_DISABLE_ZLIB TRUE CACHE BOOL "" FORCE)
set(FT_DISABLE_BZIP2 TRUE CACHE BOOL "" FORCE)
set(FT_DISABLE_PNG TRUE CACHE BOOL "" FORCE)
set(FT_DISABLE_HARFBUZZ TRUE CACHE BOOL "" FORCE)
set(FT_DISABLE_BROTLI FALSE CACHE BOOL "" FORCE)
set(BROTLIDEC_INCLUDE_DIRS "${brotli_SOURCE_DIR}/c/include" CACHE PATH "" FORCE)
set(BROTLIDEC_LIBRARIES "brotlidec_obj" CACHE STRING "" FORCE)
set(BROTLIDEC_FOUND TRUE CACHE BOOL "" FORCE)
set(SKIP_INSTALL_ALL TRUE CACHE BOOL "" FORCE)
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)

FetchContent_Declare(
    freetype
    SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/freetype"
)
FetchContent_MakeAvailable(freetype)

# Ensure Freetype::Freetype alias is available for RmlUi
if(TARGET freetype AND NOT TARGET Freetype::Freetype)
    add_library(Freetype::Freetype ALIAS freetype)
endif()

# 2b. Fetch and configure PlutoVG + LunaSVG as OBJECT libraries (avoids needing CMAKE_AR)
message(STATUS "Fetching PlutoVG and LunaSVG...")
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
FetchContent_Declare(
    plutovg
    GIT_REPOSITORY https://github.com/sammycage/plutovg.git
    GIT_TAG        v1.3.2
    GIT_SHALLOW    TRUE
    SOURCE_SUBDIR  "include"
)
FetchContent_Declare(
    lunasvg
    GIT_REPOSITORY https://github.com/sammycage/lunasvg.git
    GIT_TAG        v3.5.0
    GIT_SHALLOW    TRUE
    GIT_SUBMODULES ""
    SOURCE_SUBDIR  "include"
)
FetchContent_MakeAvailable(plutovg lunasvg)

add_library(plutovg OBJECT
    "${plutovg_SOURCE_DIR}/source/plutovg-blend.c"
    "${plutovg_SOURCE_DIR}/source/plutovg-canvas.c"
    "${plutovg_SOURCE_DIR}/source/plutovg-font.c"
    "${plutovg_SOURCE_DIR}/source/plutovg-matrix.c"
    "${plutovg_SOURCE_DIR}/source/plutovg-paint.c"
    "${plutovg_SOURCE_DIR}/source/plutovg-path.c"
    "${plutovg_SOURCE_DIR}/source/plutovg-rasterize.c"
    "${plutovg_SOURCE_DIR}/source/plutovg-surface.c"
    "${plutovg_SOURCE_DIR}/source/plutovg-ft-math.c"
    "${plutovg_SOURCE_DIR}/source/plutovg-ft-raster.c"
    "${plutovg_SOURCE_DIR}/source/plutovg-ft-stroker.c"
)
target_include_directories(plutovg
    PRIVATE "${plutovg_SOURCE_DIR}/source"
    PUBLIC  "${plutovg_SOURCE_DIR}/include"
)
target_compile_definitions(plutovg PRIVATE PLUTOVG_BUILD PUBLIC PLUTOVG_BUILD_STATIC)
set_target_properties(plutovg PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED ON)
add_library(plutovg::plutovg ALIAS plutovg)

add_library(lunasvg OBJECT
    "${lunasvg_SOURCE_DIR}/source/lunasvg.cpp"
    "${lunasvg_SOURCE_DIR}/source/graphics.cpp"
    "${lunasvg_SOURCE_DIR}/source/svgelement.cpp"
    "${lunasvg_SOURCE_DIR}/source/svggeometryelement.cpp"
    "${lunasvg_SOURCE_DIR}/source/svglayoutstate.cpp"
    "${lunasvg_SOURCE_DIR}/source/svgpaintelement.cpp"
    "${lunasvg_SOURCE_DIR}/source/svgparser.cpp"
    "${lunasvg_SOURCE_DIR}/source/svgproperty.cpp"
    "${lunasvg_SOURCE_DIR}/source/svgrenderstate.cpp"
    "${lunasvg_SOURCE_DIR}/source/svgtextelement.cpp"
)
target_include_directories(lunasvg
    PRIVATE "${lunasvg_SOURCE_DIR}/source"
    PUBLIC  "${lunasvg_SOURCE_DIR}/include"
)
target_link_libraries(lunasvg PUBLIC plutovg::plutovg)
target_compile_definitions(lunasvg PRIVATE LUNASVG_BUILD PUBLIC LUNASVG_BUILD_STATIC)
set_target_properties(lunasvg PROPERTIES CXX_STANDARD 17 CXX_STANDARD_REQUIRED ON)
add_library(lunasvg::lunasvg ALIAS lunasvg)

# 2c. Ensure stb_image.h for disk raster image loading
set(STB_IMAGE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/deps/stb")
set(STB_IMAGE_HEADER "${STB_IMAGE_DIR}/stb_image.h")
if(NOT EXISTS "${STB_IMAGE_HEADER}")
    file(MAKE_DIRECTORY "${STB_IMAGE_DIR}")
    message(STATUS "Downloading stb_image.h...")
    file(DOWNLOAD
        "https://raw.githubusercontent.com/nothings/stb/master/stb_image.h"
        "${STB_IMAGE_HEADER}"
        STATUS STB_DOWNLOAD_STATUS
        TLS_VERIFY ON
    )
    list(GET STB_DOWNLOAD_STATUS 0 STB_DOWNLOAD_CODE)
    if(NOT STB_DOWNLOAD_CODE EQUAL 0)
        message(FATAL_ERROR "Failed to download stb_image.h: ${STB_DOWNLOAD_STATUS}")
    endif()
endif()

# 3. Configure RmlUi
message(STATUS "Configuring RmlUi...")
set(RMLUI_SAMPLES OFF CACHE BOOL "Disable samples" FORCE)
set(RMLUI_TESTS OFF CACHE BOOL "Disable tests" FORCE)
set(RMLUI_PRECOMPILED_HEADERS OFF CACHE BOOL "Disable PCH" FORCE)
set(RMLUI_FONT_ENGINE "freetype" CACHE STRING "Use FreeType font engine" FORCE)
set(RMLUI_SVG_PLUGIN ON CACHE BOOL "Enable SVG plugin" FORCE)
set(RMLUI_BACKEND "auto" CACHE STRING "Backend auto" FORCE)

add_subdirectory(rmlui)

# Ensure static library macro is defined across all targets
target_compile_definitions(rmlui_core PUBLIC RMLUI_STATIC_LIB)

# 4. Build python extension module
pybind11_add_module(rmlui_engine
    src/rmlui_module.cpp
    src/blender_render_interface.cpp
    src/blender_system_interface.cpp
)

target_compile_definitions(rmlui_engine PRIVATE RMLUI_STATIC_LIB)

target_include_directories(rmlui_engine PRIVATE
    src
    rmlui/Include
    freetype/include
    "${STB_IMAGE_DIR}"
)

target_link_libraries(rmlui_engine PRIVATE
    rmlui_core
    freetype
    brotlidec_obj
    lunasvg
    plutovg
)

# Static link C++ runtime so it doesn't depend on external compiler DLLs
if(MINGW OR (CMAKE_CXX_COMPILER_ID MATCHES "Clang" AND WIN32))
    target_link_options(rmlui_engine PRIVATE -static -static-libgcc -static-libstdc++)
endif()

# Output binary directory
set_target_properties(rmlui_engine PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/../blendcss/binaries"
    LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/../blendcss/binaries"
    ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/../blendcss/binaries"
)
