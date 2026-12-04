import os
from setuptools import setup
from pybind11.setup_helpers import Pybind11Extension, build_ext

# Point BLENDER_SOURCE_DIR to a checkout of https://projects.blender.org/blender/blender
# or clone it into ./blender-main next to this setup.py
DEFAULT_BLENDER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender-main")
BLENDER_BASE = os.environ.get("BLENDER_SOURCE_DIR", DEFAULT_BLENDER_DIR)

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
        extra_compile_args=["/O2", "/std:c++17"],
    ),
]

setup(
    name="my_engine",
    version="1.0.0",
    ext_modules=ext_modules,
    cmdclass={"build_ext": build_ext},
)
