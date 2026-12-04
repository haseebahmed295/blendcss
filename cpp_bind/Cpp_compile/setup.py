import os
import sys
from setuptools import setup
from pybind11.setup_helpers import Pybind11Extension, build_ext

# Point BLENDER_SOURCE_DIR to a checkout of https://projects.blender.org/blender/blender
# or clone it into ./blender-main next to this setup.py
HERE = os.path.dirname(os.path.abspath(__file__))


def _find_blender_base() -> str:
    env_dir = os.environ.get("BLENDER_SOURCE_DIR")
    candidates = [
        env_dir,
        os.path.join(HERE, "blender-main"),
        os.path.join(HERE, "blender-main", "blender-main"),
    ]
    for c in candidates:
        if c and os.path.isdir(os.path.join(c, "source", "blender", "makesdna")):
            return c
    return env_dir or os.path.join(HERE, "blender-main")


BLENDER_BASE = _find_blender_base()

if sys.platform == "win32":
    compile_args = ["/O2", "/std:c++17"]
else:
    compile_args = ["-O2", "-std=c++17", "-fPIC"]

ext_modules = [
    Pybind11Extension(
        "my_engine",
        ["my_engine.cpp"],
        include_dirs=[
            os.path.join(BLENDER_BASE, "source", "blender", "makesdna"),
            os.path.join(BLENDER_BASE, "intern", "guardedalloc"),
            os.path.join(BLENDER_BASE, "source", "blender", "blenlib"),
        ],
        cxx_std=17,
        extra_compile_args=compile_args,
    ),
]

setup(
    name="my_engine",
    version="1.0.0",
    ext_modules=ext_modules,
    cmdclass={"build_ext": build_ext},
)
