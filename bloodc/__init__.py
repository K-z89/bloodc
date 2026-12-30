"""bloodc: a compiler for the Blood core language."""

__version__ = "0.1.0"

from .compiler import check, compile_to_c, compile_to_executable
from .errors import BloodError

__all__ = ["__version__", "BloodError", "check", "compile_to_c",
           "compile_to_executable"]
