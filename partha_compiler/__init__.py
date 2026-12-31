"""Partha language compiler."""

__version__ = "1.1.0"

from .compiler import CompileResult, compile_source

__all__ = ["CompileResult", "compile_source", "__version__"]
