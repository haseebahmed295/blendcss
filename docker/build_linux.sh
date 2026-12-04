#!/usr/bin/env bash
set -euo pipefail

WORKSPACE="${WORKSPACE:-/workspace}"
OUT_DIR="${WORKSPACE}/blendcss/binaries"
RMLUI_DIR="${WORKSPACE}/rmlui_engine"
MY_ENGINE_DIR="${WORKSPACE}/cpp_bind/Cpp_compile"

mkdir -p "${OUT_DIR}"

echo "=================================================="
echo " BlendCSS Linux x86_64 Builder (Python 3.11 & 3.13)"
echo "=================================================="

# 1. Ensure RmlUi and FreeType source trees exist (clone into /tmp if missing)
RMLUI_SRC="${RMLUI_DIR}/rmlui"
FREETYPE_SRC="${RMLUI_DIR}/freetype"

if [ ! -d "${RMLUI_SRC}/Include" ]; then
    echo "[deps] Cloning RmlUi into ${RMLUI_SRC}..."
    git clone --depth 1 https://github.com/mikke89/RmlUi.git "${RMLUI_SRC}"
fi

if [ ! -d "${FREETYPE_SRC}/include" ]; then
    echo "[deps] Cloning FreeType into ${FREETYPE_SRC}..."
    git clone --depth 1 https://gitlab.freedesktop.org/freetype/freetype.git "${FREETYPE_SRC}"
fi

# 2. Build rmlui_engine for Python 3.11 and Python 3.13
for PY_TAG in cp311-cp311 cp313-cp313; do
    PY_BIN="/opt/python/${PY_TAG}/bin/python"
    BUILD_DIR="/tmp/build_rmlui_${PY_TAG}"

    echo ""
    echo "[rmlui_engine] Configuring (${PY_TAG})..."
    cmake -B "${BUILD_DIR}" -S "${RMLUI_DIR}" -G Ninja \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DPython_EXECUTABLE="${PY_BIN}" \
        -DPYTHON_EXECUTABLE="${PY_BIN}"

    echo "[rmlui_engine] Building (${PY_TAG})..."
    cmake --build "${BUILD_DIR}" --target rmlui_engine -j"$(nproc)"
done

# 3. Build my_engine for Python 3.11 and Python 3.13 (if Blender DNA headers exist)
BLENDER_SRC="${BLENDER_SOURCE_DIR:-}"
if [ -z "${BLENDER_SRC}" ]; then
    if [ -d "${MY_ENGINE_DIR}/blender-main/source/blender/makesdna" ]; then
        BLENDER_SRC="${MY_ENGINE_DIR}/blender-main"
    elif [ -d "${MY_ENGINE_DIR}/blender-main/blender-main/source/blender/makesdna" ]; then
        BLENDER_SRC="${MY_ENGINE_DIR}/blender-main/blender-main"
    fi
fi

if [ -n "${BLENDER_SRC}" ] && [ -d "${BLENDER_SRC}/source/blender/makesdna" ]; then
    export BLENDER_SOURCE_DIR="${BLENDER_SRC}"
    for PY_TAG in cp311-cp311 cp313-cp313; do
        PY_BIN="/opt/python/${PY_TAG}/bin/python"
        WORK_COPY="/tmp/build_my_engine_${PY_TAG}"
        rm -rf "${WORK_COPY}"
        mkdir -p "${WORK_COPY}"
        cp "${MY_ENGINE_DIR}/my_engine.cpp" "${MY_ENGINE_DIR}/setup.py" "${WORK_COPY}/"

        echo ""
        echo "[my_engine] Building (${PY_TAG})..."
        (cd "${WORK_COPY}" && "${PY_BIN}" setup.py build_ext --inplace)
        cp -v "${WORK_COPY}"/my_engine*.so "${OUT_DIR}/"
    done
else
    echo ""
    echo "[my_engine] Skipped: Blender DNA headers not found."
    echo "  Clone https://projects.blender.org/blender/blender.git into cpp_bind/Cpp_compile/blender-main"
    echo "  or pass -e BLENDER_SOURCE_DIR=/path/to/blender to also compile my_engine .so binaries."
fi

echo ""
echo "=================================================="
echo " Build complete! Linux binaries in blendcss/binaries:"
ls -lh "${OUT_DIR}"/*.so 2>/dev/null || echo "  (no .so files produced)"
echo "=================================================="
