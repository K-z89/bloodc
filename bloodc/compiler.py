import os
import shutil
import subprocess
import tempfile

from .codegen import generate
from .errors import BloodError
from .parser import ImportDecl, Program, parse


def load_program(source, filename=None, _seen=None):
    program = parse(source, filename)
    decls = []
    seen = _seen if _seen is not None else set()
    if filename:
        seen.add(os.path.abspath(filename))
    for decl in program.decls:
        if isinstance(decl, ImportDecl):
            if not filename:
                raise BloodError(
                    "imports need a file path to resolve relative to",
                    decl.line, decl.col, filename)
            path = os.path.normpath(
                os.path.join(os.path.dirname(os.path.abspath(filename)),
                             decl.path))
            if path in seen:
                continue
            if not os.path.isfile(path):
                raise BloodError(f"imported file not found: {decl.path}",
                                 decl.line, decl.col, filename)
            with open(path, encoding="utf-8") as fh:
                imported = load_program(fh.read(), path, seen)
            decls.extend(imported.decls)
        else:
            decls.append(decl)
    return Program(decls=decls)


def compile_to_c(source, filename=None, test_mode=False, target="native"):
    program = load_program(source, filename)
    return generate(program, filename, test_mode=test_mode, target=target)


def check(source, filename=None):
    compile_to_c(source, filename, test_mode=False)


def compile_to_executable(source, output, filename=None, test_mode=False,
                          emit_c=None, cc=None, target="native"):
    c_code = compile_to_c(source, filename, test_mode=test_mode, target=target)
    if emit_c:
        with open(emit_c, "w", encoding="utf-8") as fh:
            fh.write(c_code)
    if target == "wasm":
        compiler = cc or shutil.which("clang")
        if not compiler:
            raise BloodError("WebAssembly output needs clang")
    else:
        compiler = cc or os.environ.get("CC") or shutil.which("cc") \
            or shutil.which("gcc")
    if not compiler:
        raise BloodError("no C compiler found; install gcc/clang or set CC")
    with tempfile.TemporaryDirectory(prefix="bloodc-") as tmp:
        c_path = os.path.join(tmp, "main.c")
        with open(c_path, "w", encoding="utf-8") as fh:
            fh.write(c_code)
        if target == "wasm":
            command = [compiler, "--target=wasm32", "-nostdlib", "-O2", "-fno-builtin",
                       "-Wl,--no-entry", "-Wl,--export=main",
                       "-Wl,--export-memory", "-Wl,--allow-undefined",
                       c_path, "-o", output]
        else:
            command = [compiler, "-std=c99", "-O2", "-Wall", "-Wextra",
                       "-Wno-unused-parameter", "-Wno-unused-variable",
                       "-Wno-unused-function", "-Wno-duplicate-decl-specifier",
                       c_path, "-o", output, "-lm"]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            raise BloodError(
                "the C compiler rejected the generated code:\n" + result.stderr)
    return output
