import argparse
import os
import subprocess
import sys
import tempfile

from . import __version__
from .compiler import compile_to_c, compile_to_executable
from .errors import BloodError


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="bloodc",
        description="Compiler for the Blood core language (compiles to native code via C).")
    parser.add_argument("input", help="Blood source file (.blood)")
    parser.add_argument("-o", "--output", help="output executable path")
    parser.add_argument("--emit-c", metavar="FILE",
                        help="also write the generated C code to FILE")
    parser.add_argument("--check", action="store_true",
                        help="type-check only, do not produce an executable")
    parser.add_argument("--test", action="store_true",
                        help="build and run the file's test blocks")
    parser.add_argument("--version", action="version",
                        version=f"bloodc {__version__}")
    args = parser.parse_args(argv)

    try:
        with open(args.input, encoding="utf-8") as fh:
            source = fh.read()
    except OSError as exc:
        print(f"bloodc: {exc}", file=sys.stderr)
        return 1

    try:
        if args.check:
            compile_to_c(source, args.input)
            print(f"{args.input}: ok")
            return 0
        if args.test:
            with tempfile.TemporaryDirectory(prefix="bloodc-test-") as tmp:
                exe = os.path.join(tmp, "tests")
                compile_to_executable(source, exe, args.input,
                                      test_mode=True, emit_c=args.emit_c)
                return subprocess.run([exe]).returncode
        output = args.output or os.path.splitext(os.path.basename(args.input))[0]
        compile_to_executable(source, output, args.input, emit_c=args.emit_c)
        print(f"compiled {args.input} -> {output}")
        return 0
    except BloodError as exc:
        print(exc.format_with_source(source), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
