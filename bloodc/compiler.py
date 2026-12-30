import os
import shutil
import subprocess
import tempfile

from .codegen import generate
from .errors import BloodError
from .parser import parse


def compile_to_c(source, filename=None, test_mode=False):
    program = parse(source, filename)
    return generate(program, filename, test_mode=test_mode)


def check(source, filename=None):
    compile_to_c(source, filename, test_mode=False)


def compile_to_executable(source, output, filename=None, test_mode=False,
                          emit_c=None, cc=None):
    c_code = compile_to_c(source, filename, test_mode=test_mode)
    if emit_c:
        with open(emit_c, "w", encoding="utf-8") as fh:
            fh.write(c_code)
    compiler = cc or os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc")
    if not compiler:
        raise BloodError("no C compiler found; install gcc/clang or set CC")
    with tempfile.TemporaryDirectory(prefix="bloodc-") as tmp:
        c_path = os.path.join(tmp, "main.c")
        with open(c_path, "w", encoding="utf-8") as fh:
            fh.write(c_code)
        result = subprocess.run(
            [compiler, "-std=c99", "-O2", "-Wall", "-Wextra",
             "-Wno-unused-parameter", "-Wno-unused-variable",
             c_path, "-o", output, "-lm"],
            capture_output=True, text=True)
        if result.returncode != 0:
            raise BloodError(
                "the C compiler rejected the generated code:\n" + result.stderr)
    return output
