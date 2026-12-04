# RmlUi Engine Build Script for Blender blendcss
# Compiles rmlui_engine.pyd statically using Clang and Ninja

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

$ClangPath = "C:\Program Files\Windhawk\Compiler\bin\clang++.exe"
$ClangCPath = "C:\Program Files\Windhawk\Compiler\bin\clang-20.exe"

if (-not (Test-Path $ClangPath)) {
    Write-Error "Clang compiler not found at '$ClangPath'."
}

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " Building rmlui_engine for Blender blendcss" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# 1. Configure and Build for Python 3.11 (Blender 4.x)
Write-Host "`n[1/4] Configuring CMake for Python 3.11 (Blender 4.x)..." -ForegroundColor Yellow
cmake -B build -S . -G "Ninja" `
    -DCMAKE_C_COMPILER="$ClangCPath" `
    -DCMAKE_CXX_COMPILER="$ClangPath" `
    '-DCMAKE_CXX_FLAGS=--target=x86_64-w64-windows-gnu' `
    '-DCMAKE_C_FLAGS=--target=x86_64-w64-windows-gnu' `
    '-DCMAKE_POLICY_VERSION_MINIMUM=3.5'
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "`n[2/4] Compiling rmlui_engine for Python 3.11..." -ForegroundColor Yellow
cmake --build build --config Release --target rmlui_engine
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# 2. Configure and Build for Python 3.13 (Blender 5.x)
$Py313Dir = Join-Path $ScriptDir "deps\python313"
if (Test-Path $Py313Dir) {
    Write-Host "`n[3/4] Configuring CMake for Python 3.13 (Blender 5.x)..." -ForegroundColor Yellow
    cmake -B build313 -S . -G "Ninja" `
        -DCMAKE_C_COMPILER="$ClangCPath" `
        -DCMAKE_CXX_COMPILER="$ClangPath" `
        '-DCMAKE_CXX_FLAGS=--target=x86_64-w64-windows-gnu' `
        '-DCMAKE_C_FLAGS=--target=x86_64-w64-windows-gnu' `
        '-DCMAKE_POLICY_VERSION_MINIMUM=3.5' `
        "-DFETCHCONTENT_SOURCE_DIR_PYBIND11=$ScriptDir/build/_deps/pybind11-src" `
        "-DFETCHCONTENT_SOURCE_DIR_BROTLI=$ScriptDir/build/_deps/brotli-src" `
        "-DFETCHCONTENT_SOURCE_DIR_PLUTOVG=$ScriptDir/build/_deps/plutovg-src" `
        "-DFETCHCONTENT_SOURCE_DIR_LUNASVG=$ScriptDir/build/_deps/lunasvg-src" `
        "-DPYBIND11_PYTHONLIBS_OVERWRITE=OFF" `
        "-DPYTHON_EXECUTABLE=C:/Program Files/Blender Foundation/Blender 5.2/5.2/python/bin/python.exe" `
        "-DPYTHON_INCLUDE_DIR:PATH=$ScriptDir/deps/python313/include" `
        "-DPYTHON_LIBRARY:FILEPATH=$ScriptDir/deps/python313/libs/python313.lib"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "`n[4/4] Compiling rmlui_engine for Python 3.13..." -ForegroundColor Yellow
    cmake --build build313 --config Release --target rmlui_engine
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$Bin311 = Join-Path $ScriptDir "..\blendcss\binaries\rmlui_engine.cp311-win_amd64.pyd"
$Bin313 = Join-Path $ScriptDir "..\blendcss\binaries\rmlui_engine.cp313-win_amd64.pyd"

if ((Test-Path $Bin311) -or (Test-Path $Bin313)) {
    Write-Host "`n[SUCCESS] Build completed successfully!" -ForegroundColor Green
    if (Test-Path $Bin311) { Write-Host "  -> Python 3.11: $Bin311" -ForegroundColor Green }
    if (Test-Path $Bin313) { Write-Host "  -> Python 3.13: $Bin313" -ForegroundColor Green }
} else {
    Write-Error "Build finished but no binaries were found."
}
