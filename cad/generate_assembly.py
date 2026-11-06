"""Compatibility entry point: run in FreeCAD's Python environment."""

from condenserlab.cli import main

if __name__ == "__main__":
    main(["cad", *__import__("sys").argv[1:]])
