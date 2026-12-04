# Building Linux Binaries with Docker (WSL2 / Linux)

`Dockerfile.linux` uses `quay.io/pypa/manylinux_2_28_x86_64` (portable `glibc 2.28`) to compile **BlendCSS** native extensions for **Linux x86_64** across both **Python 3.11** (Blender 4.2–4.5) and **Python 3.13** (Blender 5.0+).

## Output Binaries

All compiled `.so` files are written directly to `blendcss/binaries/`:

- `rmlui_engine.cpython-311-x86_64-linux-gnu.so`
- `rmlui_engine.cpython-313-x86_64-linux-gnu.so`
- `my_engine.cpython-311-x86_64-linux-gnu.so` *(when Blender DNA headers are present)*
- `my_engine.cpython-313-x86_64-linux-gnu.so` *(when Blender DNA headers are present)*

## Usage

### From WSL2 (Ubuntu)

```bash
cd /mnt/c/Users/<you>/Documents/Addons-Projects/blgpu
docker build -f docker/Dockerfile.linux -t blendcss-linux-builder .
docker run --rm -v "$(pwd):/workspace" blendcss-linux-builder
```

### From Windows PowerShell (with Docker Desktop)

```powershell
docker build -f docker/Dockerfile.linux -t blendcss-linux-builder .
docker run --rm -v "${PWD}:/workspace" blendcss-linux-builder
```

## Notes

- If `rmlui_engine/rmlui` or `rmlui_engine/freetype` are missing, `build_linux.sh` clones them automatically.
- To also compile `my_engine` `.so` binaries, make sure Blender's source tree is cloned at `cpp_bind/Cpp_compile/blender-main/` (or pass `-e BLENDER_SOURCE_DIR=/path/to/blender`).
