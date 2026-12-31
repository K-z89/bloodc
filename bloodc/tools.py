import dataclasses
import json
import os
import subprocess
import tempfile

from .compiler import compile_to_executable
from .errors import BloodError
from .parser import parse


def ast_to_json(source, filename=None):
    program = parse(source, filename)

    def convert(value):
        if dataclasses.is_dataclass(value):
            result = {"node": type(value).__name__}
            for field in dataclasses.fields(value):
                if field.name in ("line", "col"):
                    continue
                result[field.name] = convert(getattr(value, field.name))
            return result
        if isinstance(value, (list, tuple)):
            return [convert(item) for item in value]
        return value

    return json.dumps(convert(program), indent=2, ensure_ascii=False)


def format_source(source):
    lines = []
    depth = 0
    for raw in source.splitlines():
        stripped = raw.strip()
        if not stripped:
            if lines and lines[-1] != "":
                lines.append("")
            continue
        if stripped.startswith("}"):
            depth = max(depth - 1, 0)
        lines.append("    " * depth + stripped)
        code_only = []
        in_str = False
        prev = ""
        for ch in stripped:
            if ch == '"' and prev != "\\":
                in_str = not in_str
            if not in_str:
                code_only.append(ch)
            prev = ch
        code_only = "".join(code_only).split("//")[0]
        opens = code_only.count("{") - code_only.count("}")
        if opens > 0:
            depth += opens
        elif opens < 0 and not stripped.startswith("}"):
            depth = max(depth + opens, 0)
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines) + "\n"


DECL_STARTERS = ("fn ", "pub fn", "struct ", "enum ", "impl ", "const ",
                 "type ", "test ", "import ")


def repl(input_fn=input, print_fn=print):
    print_fn("bloodc REPL — type Blood code, :help for commands, 'exit' to quit")
    decls = []
    statements = []
    printed = ""
    while True:
        try:
            line = input_fn("blood> ")
        except EOFError:
            print_fn("")
            return 0
        stripped = line.strip()
        if stripped in ("exit", "quit", ":exit", ":quit"):
            return 0
        if stripped == ":help":
            print_fn(":help  this help\n:clear forget declarations & statements\n"
                     ":decls list declarations\n:exit  quit")
            continue
        if stripped == ":clear":
            decls.clear(); statements.clear(); printed = ""
            print_fn("cleared")
            continue
        if stripped == ":decls":
            print_fn("\n".join(decls) if decls else "(no declarations)")
            continue
        if not stripped:
            continue
        is_decl = stripped.startswith(DECL_STARTERS)
        if is_decl:
            decls.append(line)
        else:
            statements.append(line)
        source = "\n".join(decls) + "\npub fn main() {\n" + \
            "\n".join(statements) + "\n}\n"
        try:
            with tempfile.TemporaryDirectory(prefix="bloodc-repl-") as tmp:
                exe = os.path.join(tmp, "repl")
                compile_to_executable(source, exe, "repl.blood")
                result = subprocess.run([exe], capture_output=True, text=True,
                                        timeout=10)
            if result.returncode != 0:
                raise BloodError(result.stderr.strip() or "program failed")
            output = result.stdout
            if output.startswith(printed):
                new_output = output[len(printed):]
            else:
                new_output = output
            printed = output
            if new_output:
                print_fn(new_output, end="" if new_output.endswith("\n") else "\n")
        except BloodError as exc:
            if is_decl:
                decls.pop()
            else:
                statements.pop()
            print_fn(str(exc))
