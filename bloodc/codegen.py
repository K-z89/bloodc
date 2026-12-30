import json

from .errors import BloodError
from . import parser as ast

INT_TYPES = {"i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64", "isize", "usize"}
FLOAT_TYPES = {"f32", "f64"}
C_TYPES = {
    "i8": "int8_t", "i16": "int16_t", "i32": "int32_t", "i64": "int64_t",
    "u8": "uint8_t", "u16": "uint16_t", "u32": "uint32_t", "u64": "uint64_t",
    "isize": "int64_t", "usize": "uint64_t",
    "f32": "float", "f64": "double", "bool": "bool", "str": "const char*",
    "void": "void",
}
NUMERIC_RANK = {"u8": 1, "i8": 1, "u16": 2, "i16": 2, "u32": 3, "i32": 3,
                "u64": 4, "i64": 4, "usize": 4, "isize": 4, "f32": 5, "f64": 6}


def is_int(t):
    return t in INT_TYPES


def is_num(t):
    return t in INT_TYPES or t in FLOAT_TYPES


def is_array(t):
    return isinstance(t, tuple) and t[0] == "array"


def is_struct(t):
    return isinstance(t, tuple) and t[0] == "struct"


def is_enum(t):
    return isinstance(t, tuple) and t[0] == "enum"


def type_name(t):
    if is_array(t):
        return f"[{type_name(t[1])}]"
    if is_struct(t) or is_enum(t):
        return t[1]
    return str(t)


class Var:
    def __init__(self, c_name, type_, mut, is_ptr=False):
        self.c_name = c_name
        self.type = type_
        self.mut = mut
        self.is_ptr = is_ptr


class CodeGen:
    def __init__(self, program, filename=None, test_mode=False):
        self.program = program
        self.filename = filename
        self.test_mode = test_mode
        self.structs = {}
        self.enums = {}
        self.functions = {}
        self.consts = {}
        self.aliases = {}
        self.tests = []
        self.array_elems = set()
        self.counter = 0
        self.scopes = []
        self.loop_depth = 0
        self.current_ret = "void"
        self.collect_decls()

    def error(self, message, node=None):
        raise BloodError(message, getattr(node, "line", None),
                         getattr(node, "col", None), self.filename)

    def fresh(self, prefix="v"):
        self.counter += 1
        return f"blood_{prefix}_{self.counter}"

    def collect_decls(self):
        for decl in self.program.decls:
            if isinstance(decl, ast.StructDecl):
                if decl.name in self.structs:
                    self.error(f"duplicate struct '{decl.name}'", decl)
                self.structs[decl.name] = decl
            elif isinstance(decl, ast.EnumDecl):
                if decl.name in self.enums:
                    self.error(f"duplicate enum '{decl.name}'", decl)
                self.enums[decl.name] = decl
            elif isinstance(decl, ast.FnDecl):
                if decl.name in self.functions:
                    self.error(f"duplicate function '{decl.name}'", decl)
                self.functions[decl.name] = decl
            elif isinstance(decl, ast.ConstDecl):
                self.consts[decl.name] = decl
            elif isinstance(decl, ast.TypeAlias):
                self.aliases[decl.name] = decl
            elif isinstance(decl, ast.TestDecl):
                self.tests.append(decl)
        for decl in list(self.structs.values()):
            decl.resolved_fields = [(name, self.resolve_type(t, decl))
                                    for name, t in decl.fields]
        for decl in list(self.enums.values()):
            decl.resolved_variants = [
                (name, self.resolve_type(t, decl) if t else None)
                for name, t in decl.variants]
        for decl in list(self.functions.values()):
            decl.resolved_params = [
                (p.name, self.resolve_type(p.type, p), p.mut) for p in decl.params]
            decl.resolved_ret = self.resolve_type(decl.ret, decl) if decl.ret else "void"
        for decl in list(self.consts.values()):
            decl.resolved_type = self.resolve_type(decl.type, decl) if decl.type else None

    def resolve_type(self, tref, node=None):
        if tref is None:
            return "void"
        if tref.name == "slice":
            return ("array", self.resolve_type(tref.elem, node))
        name = tref.name
        if name in self.aliases:
            return self.resolve_type(self.aliases[name].type, node)
        if name in C_TYPES:
            return name
        if name == "String":
            return "str"
        if name in self.structs:
            return ("struct", name)
        if name in self.enums:
            return ("enum", name)
        if name == "Option" and tref.args:
            inner = self.resolve_type(tref.args[0], node)
            return ("array", inner)
        self.error(f"unknown type '{name}'", tref)

    def alias_of(self, tref):
        if tref is not None and tref.name in self.aliases:
            return self.aliases[tref.name]
        return None

    def c_type(self, t):
        if is_array(t):
            self.array_elems.add(t[1])
            return f"BloodArray_{self.type_suffix(t[1])}"
        if is_struct(t) or is_enum(t):
            return f"Blood_{t[1]}"
        return C_TYPES[t]

    def type_suffix(self, t):
        if is_array(t):
            return "array_" + self.type_suffix(t[1])
        if is_struct(t) or is_enum(t):
            return t[1]
        return t

    def generate(self):
        consts_code = self.gen_consts()
        bodies = []
        for decl in self.program.decls:
            if isinstance(decl, ast.FnDecl) and decl.name != "main":
                bodies.append(self.gen_function(decl))
        main_decl = self.functions.get("main")
        if self.test_mode:
            bodies.append(self.gen_test_main())
        elif main_decl is not None:
            bodies.append(self.gen_function(main_decl, is_main=True))
        else:
            self.error("no 'main' function found (use --test to run test blocks)")

        parts = [self.prelude()]
        parts.append(self.gen_array_typedefs())
        parts.append(self.gen_type_decls())
        parts.append(self.gen_array_helpers())
        parts.append(self.gen_prototypes())
        parts.append(consts_code)
        parts.extend(bodies)
        return "\n\n".join(p for p in parts if p) + "\n"

    def prelude(self):
        return """#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char* blood_str_concat(const char* a, const char* b) {
    size_t la = strlen(a), lb = strlen(b);
    char* out = (char*)malloc(la + lb + 1);
    memcpy(out, a, la);
    memcpy(out + la, b, lb + 1);
    return out;
}
static void blood_assert_fail(const char* file, int line) {
    fprintf(stderr, "assertion failed at %s:%d\\n", file, line);
    exit(1);
}"""

    def gen_type_decls(self):
        out = []
        for name, decl in self.structs.items():
            fields = "\n".join(
                f"    {self.c_type(t)} {fname};"
                for fname, t in decl.resolved_fields)
            out.append(f"typedef struct {{\n{fields}\n}} Blood_{name};")
        for name, decl in self.enums.items():
            tags = ", ".join(f"BLOOD_{name}_{v} = {i}"
                             for i, (v, _) in enumerate(decl.resolved_variants))
            payloads = [(v, t) for v, t in decl.resolved_variants if t]
            if payloads:
                union = "\n".join(f"        {self.c_type(t)} {v};"
                                  for v, t in payloads)
                body = f"    int tag;\n    union {{\n{union}\n    }} data;"
            else:
                body = "    int tag;"
            out.append(f"enum {{ {tags} }};\ntypedef struct {{\n{body}\n}} Blood_{name};")
        return "\n\n".join(out)

    def collect_array_elems(self):
        def visit(t):
            if is_array(t):
                self.array_elems.add(t[1])
                visit(t[1])
        for decl in self.structs.values():
            for _, t in decl.resolved_fields:
                visit(t)
        for decl in self.enums.values():
            for _, t in decl.resolved_variants:
                if t:
                    visit(t)
        for decl in self.functions.values():
            for _, t, _ in decl.resolved_params:
                visit(t)
            visit(decl.resolved_ret)

    def gen_array_typedefs(self):
        self.collect_array_elems()
        out = []
        seen = set()
        def depth(t):
            return 1 + depth(t[1]) if is_array(t) else 0
        pending = sorted(self.array_elems, key=depth)
        while pending:
            elem = pending.pop(0)
            if elem in seen:
                continue
            seen.add(elem)
            if is_array(elem):
                pending.append(elem[1])
                self.array_elems.add(elem[1])
            suffix = self.type_suffix(elem)
            out.append(f"typedef struct {{ {self.c_type(elem)}* data; int64_t len; }} BloodArray_{suffix};")
        return "\n".join(out)

    def gen_array_helpers(self):
        out = []
        pending = list(self.array_elems)
        seen = set()
        while pending:
            elem = pending.pop()
            if elem in seen:
                continue
            seen.add(elem)
            if is_array(elem):
                pending.append(elem[1])
            suffix = self.type_suffix(elem)
            c_elem = self.c_type(elem)
            if is_array(elem):
                pending.append(elem[1])
            out.append(f"""static BloodArray_{suffix} blood_make_array_{suffix}({c_elem}* items, int64_t len) {{
    BloodArray_{suffix} out;
    out.len = len;
    out.data = ({c_elem}*)malloc(sizeof({c_elem}) * (size_t)(len > 0 ? len : 1));
    if (len > 0) memcpy(out.data, items, sizeof({c_elem}) * (size_t)len);
    return out;
}}
static BloodArray_{suffix} blood_slice_array_{suffix}(BloodArray_{suffix} arr, int64_t start, int64_t end) {{
    if (start < 0) start = 0;
    if (end < start) end = start;
    if (end > arr.len) end = arr.len;
    BloodArray_{suffix} out;
    out.data = arr.data + start;
    out.len = end - start;
    return out;
}}""")
        return "\n\n".join(out)

    def fn_signature(self, decl, is_main=False):
        if is_main:
            return "int main(void)"
        params = []
        for pname, ptype, mut in decl.resolved_params:
            c = self.c_type(ptype)
            if mut and (is_struct(ptype) or is_enum(ptype) or is_array(ptype)):
                params.append(f"{c}* blood_p_{pname}")
            else:
                params.append(f"{c} blood_p_{pname}")
        return f"{self.c_type(decl.resolved_ret)} blood_fn_{decl.name}({', '.join(params) or 'void'})"

    def gen_prototypes(self):
        return "\n".join(self.fn_signature(d) + ";"
                         for d in self.functions.values() if d.name != "main")

    def gen_consts(self):
        out = []
        self.scopes = [{}]
        for name, decl in self.consts.items():
            code, typ = self.gen_expr(decl.value, expected=decl.resolved_type)
            ctype = self.c_type(decl.resolved_type or typ)
            out.append(f"static const {ctype} blood_const_{name} = {code};")
            decl.resolved_type = decl.resolved_type or typ
        self.scopes = []
        return "\n".join(out)

    def gen_test_main(self):
        lines = ["int main(void) {"]
        for decl in self.tests:
            self.scopes = [{}]
            self.current_ret = "void"
            body = self.gen_block(decl.body)
            lines.append(f'    printf("test %s ... ", {json.dumps(decl.name)});')
            lines.append("    {")
            lines.append(body)
            lines.append("    }")
            lines.append('    printf("ok\\n");')
        lines.append(f'    printf("{len(self.tests)} test(s) passed\\n");')
        lines.append("    return 0;")
        lines.append("}")
        return "\n".join(lines)

    def gen_function(self, decl, is_main=False):
        self.scopes = [{}]
        self.loop_depth = 0
        self.current_ret = "void" if is_main else decl.resolved_ret
        for pname, ptype, mut in decl.resolved_params:
            is_ptr = mut and (is_struct(ptype) or is_enum(ptype) or is_array(ptype))
            self.declare(pname, Var(f"blood_p_{pname}", ptype, mut, is_ptr), decl)
        body_lines = []
        self.gen_block_into(decl.body, body_lines, tail_as_return=True)
        if is_main:
            body_lines.append("return 0;")
        elif decl.resolved_ret != "void":
            body_lines.append("return 0;")
        signature = self.fn_signature(decl, is_main)
        indented = "\n".join("    " + line if line else line
                             for line in "\n".join(body_lines).split("\n"))
        return f"{signature} {{\n{indented}\n}}"

    def declare(self, name, var, node=None):
        if name != "_" and name in self.scopes[-1]:
            self.error(f"duplicate variable '{name}' in this scope", node)
        self.scopes[-1][name] = var

    def lookup(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def gen_block(self, block):
        lines = []
        self.gen_block_into(block, lines)
        return "\n".join(lines)

    def gen_block_into(self, block, lines, tail_as_return=False):
        self.scopes.append({})
        for stmt in block.stmts:
            self.gen_stmt(stmt, lines)
        if block.tail is not None:
            if tail_as_return and self.current_ret != "void":
                self.gen_return_value(block.tail, lines)
            elif isinstance(block.tail, (ast.If, ast.Match)):
                self.gen_branch_stmt(block.tail, lines)
            elif isinstance(block.tail, ast.Block):
                lines.append("{")
                self.gen_block_into(block.tail, lines)
                lines.append("}")
            else:
                code, _ = self.gen_expr(block.tail)
                lines.append(f"(void)({code});")
        self.scopes.pop()

    def gen_return_value(self, expr, lines):
        if isinstance(expr, (ast.If, ast.Match, ast.Block)):
            tmp = self.fresh("ret")
            lines.append(f"{self.c_type(self.current_ret)} {tmp};")
            self.gen_assign_from(tmp, self.current_ret, expr, lines)
            lines.append(f"return {tmp};")
        else:
            code, typ = self.gen_expr(expr, expected=self.current_ret)
            self.check_assignable(self.current_ret, typ, expr)
            lines.append(f"return {self.cast(code, typ, self.current_ret)};")

    def check_assignable(self, expected, actual, node):
        if expected == actual:
            return
        if is_num(expected) and is_num(actual):
            return
        if expected == "void" or actual == "void":
            self.error(f"type mismatch: expected {type_name(expected)}, "
                       f"got {type_name(actual)}", node)
        self.error(f"type mismatch: expected {type_name(expected)}, "
                   f"got {type_name(actual)}", node)

    def cast(self, code, actual, expected):
        if actual == expected or not (is_num(actual) and is_num(expected)):
            return code
        return f"({self.c_type(expected)})({code})"

    def check_refinement(self, alias, expr):
        if alias is None or alias.predicate is None:
            return
        value = self.const_eval(expr)
        if value is None:
            return
        self.scopes.append({"self": Var(str(value), "i64", False)})
        try:
            ok = self.const_eval(alias.predicate)
        finally:
            self.scopes.pop()
        if ok is False:
            self.error(f"value {value} is outside the range of {alias.name}", expr)

    def const_eval(self, expr):
        if isinstance(expr, ast.Literal) and expr.kind in ("int", "float", "bool"):
            return expr.value
        if isinstance(expr, ast.Ident):
            var = self.lookup(expr.name)
            if var is not None:
                try:
                    return int(var.c_name)
                except (TypeError, ValueError):
                    return None
            return None
        if isinstance(expr, ast.Unary):
            v = self.const_eval(expr.expr)
            if v is None:
                return None
            return {"-": -v, "!": not v, "~": ~v}.get(expr.op)
        if isinstance(expr, ast.BinOp):
            a = self.const_eval(expr.left)
            b = self.const_eval(expr.right)
            if a is None or b is None:
                return None
            ops = {
                "+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b,
                "/": lambda: a / b if b else None, "%": lambda: a % b if b else None,
                "==": lambda: a == b, "!=": lambda: a != b,
                "<": lambda: a < b, ">": lambda: a > b,
                "<=": lambda: a <= b, ">=": lambda: a >= b,
                "&&": lambda: bool(a and b), "||": lambda: bool(a or b),
            }
            fn = ops.get(expr.op)
            return fn() if fn else None
        return None

    def gen_stmt(self, stmt, lines):
        if isinstance(stmt, ast.Let):
            declared = self.resolve_type(stmt.type, stmt) if stmt.type else None
            self.check_refinement(self.alias_of(stmt.type), stmt.value)
            c_name = self.fresh(stmt.name if stmt.name != "_" else "tmp")
            if isinstance(stmt.value, (ast.If, ast.Match, ast.Block)):
                if declared is None:
                    self.error("a type annotation is required when initializing "
                               "from if/match/block", stmt)
                lines.append(f"{self.c_type(declared)} {c_name};")
                self.declare(stmt.name, Var(c_name, declared, stmt.mut), stmt)
                self.gen_assign_from(c_name, declared, stmt.value, lines)
                return
            code, typ = self.gen_expr(stmt.value, expected=declared)
            typ = declared or typ
            if declared:
                self.check_assignable(declared, typ, stmt.value)
                code = self.cast(code, typ, declared)
            if stmt.name == "_":
                lines.append(f"(void)({code});")
                return
            lines.append(f"{self.c_type(typ)} {c_name} = {code};")
            self.declare(stmt.name, Var(c_name, typ, stmt.mut), stmt)
            return
        if isinstance(stmt, ast.ExprStmt):
            if isinstance(stmt.expr, (ast.If, ast.Match)):
                self.gen_branch_stmt(stmt.expr, lines)
            elif isinstance(stmt.expr, ast.Block):
                lines.append("{")
                self.gen_block_into(stmt.expr, lines)
                lines.append("}")
            else:
                code, _ = self.gen_expr(stmt.expr)
                lines.append(f"(void)({code});")
            return
        if isinstance(stmt, ast.Return):
            if stmt.value is None:
                lines.append("return;" if self.current_ret == "void" else "return 0;")
            elif self.current_ret == "void":
                code, _ = self.gen_expr(stmt.value)
                lines.append(f"(void)({code});")
                lines.append("return;")
            else:
                self.gen_return_value(stmt.value, lines)
            return
        if isinstance(stmt, ast.While):
            cond, typ = self.gen_expr(stmt.cond)
            if typ != "bool":
                self.error("while condition must be bool", stmt.cond)
            lines.append(f"while ({cond}) {{")
            self.loop_depth += 1
            self.gen_block_into(stmt.body, lines)
            self.loop_depth -= 1
            lines.append("}")
            return
        if isinstance(stmt, ast.Loop):
            lines.append("while (true) {")
            self.loop_depth += 1
            self.gen_block_into(stmt.body, lines)
            self.loop_depth -= 1
            lines.append("}")
            return
        if isinstance(stmt, ast.For):
            self.gen_for(stmt, lines)
            return
        if isinstance(stmt, ast.Break):
            if not self.loop_depth:
                self.error("break outside of a loop", stmt)
            lines.append("break;")
            return
        if isinstance(stmt, ast.Continue):
            if not self.loop_depth:
                self.error("continue outside of a loop", stmt)
            lines.append("continue;")
            return
        if isinstance(stmt, ast.Assert):
            code, typ = self.gen_expr(stmt.expr)
            if typ != "bool":
                self.error("assert expects a bool", stmt.expr)
            lines.append(f"if (!({code})) blood_assert_fail(__FILE__, __LINE__);")
            return
        if isinstance(stmt, ast.Assign):
            self.gen_assign(stmt, lines)
            return
        self.error(f"unsupported statement {type(stmt).__name__}", stmt)

    def gen_for(self, stmt, lines):
        iterable = stmt.iterable
        if isinstance(iterable, ast.Range):
            start, st = self.gen_expr(iterable.start)
            end, et = self.gen_expr(iterable.end)
            if not (is_int(st) and is_int(et)):
                self.error("range bounds must be integers", stmt)
            var_type = self.promote(st, et)
            c_name = self.fresh(stmt.var if stmt.var != "_" else "i")
            cmp_op = "<=" if iterable.inclusive else "<"
            lines.append(f"for ({self.c_type(var_type)} {c_name} = {start}; "
                         f"{c_name} {cmp_op} {end}; {c_name}++) {{")
            self.scopes.append({})
            if stmt.var != "_":
                self.declare(stmt.var, Var(c_name, var_type, False), stmt)
            self.loop_depth += 1
            self.gen_block_into(stmt.body, lines)
            self.loop_depth -= 1
            self.scopes.pop()
            lines.append("}")
            return
        code, typ = self.gen_expr(iterable)
        if not is_array(typ):
            self.error("for loop needs a range or an array", stmt)
        arr = self.fresh("arr")
        idx = self.fresh("idx")
        c_name = self.fresh(stmt.var if stmt.var != "_" else "item")
        lines.append(f"{self.c_type(typ)} {arr} = {code};")
        lines.append(f"for (int64_t {idx} = 0; {idx} < {arr}.len; {idx}++) {{")
        lines.append(f"{self.c_type(typ[1])} {c_name} = {arr}.data[{idx}];")
        self.scopes.append({})
        if stmt.var != "_":
            self.declare(stmt.var, Var(c_name, typ[1], False), stmt)
        self.loop_depth += 1
        self.gen_block_into(stmt.body, lines)
        self.loop_depth -= 1
        self.scopes.pop()
        lines.append("}")

    def gen_assign(self, stmt, lines):
        target = stmt.target
        if isinstance(target, ast.Ident):
            var = self.lookup(target.name)
            if var is None:
                self.error(f"undefined variable '{target.name}'", target)
            if not var.mut:
                self.error(f"cannot assign to immutable variable '{target.name}' "
                           "(declare it with 'let mut')", target)
            lhs = f"(*{var.c_name})" if var.is_ptr else var.c_name
            target_type = var.type
        elif isinstance(target, ast.FieldAccess):
            lhs, target_type = self.gen_lvalue(target)
        elif isinstance(target, ast.Index):
            lhs, target_type = self.gen_lvalue(target)
        else:
            self.error("invalid assignment target", target)
        if isinstance(stmt.value, (ast.If, ast.Match, ast.Block)) and stmt.op == "=":
            self.gen_assign_from(lhs, target_type, stmt.value, lines)
            return
        code, typ = self.gen_expr(stmt.value, expected=target_type)
        self.check_assignable(target_type, typ, stmt.value)
        code = self.cast(code, typ, target_type)
        lines.append(f"{lhs} {stmt.op} {code};")

    def gen_lvalue(self, expr):
        if isinstance(expr, ast.Ident):
            var = self.lookup(expr.name)
            if var is None:
                self.error(f"undefined variable '{expr.name}'", expr)
            return (f"(*{var.c_name})" if var.is_ptr else var.c_name), var.type
        if isinstance(expr, ast.FieldAccess):
            obj_code, obj_type = self.gen_expr(expr.obj)
            if is_struct(obj_type):
                decl = self.structs[obj_type[1]]
                for fname, ftype in decl.resolved_fields:
                    if fname == expr.name:
                        sep = "->" if self.is_ptr_expr(expr.obj) else "."
                        base = self.ptr_base(expr.obj, obj_code)
                        return f"{base}{sep}{fname}", ftype
                self.error(f"struct {obj_type[1]} has no field '{expr.name}'", expr)
            self.error(f"field access on non-struct {type_name(obj_type)}", expr)
        if isinstance(expr, ast.Index):
            obj_code, obj_type = self.gen_expr(expr.obj)
            idx_code, idx_type = self.gen_expr(expr.index)
            if is_array(obj_type):
                return f"{obj_code}.data[{idx_code}]", obj_type[1]
            self.error("index assignment needs an array", expr)
        self.error("invalid assignment target", expr)

    def is_ptr_expr(self, expr):
        return isinstance(expr, ast.Ident) and \
            (self.lookup(expr.name) is not None and self.lookup(expr.name).is_ptr)

    def ptr_base(self, expr, code):
        if self.is_ptr_expr(expr):
            var = self.lookup(expr.name)
            return var.c_name
        return code

    def gen_branch_stmt(self, expr, lines):
        if isinstance(expr, ast.If):
            cond, typ = self.gen_expr(expr.cond)
            if typ != "bool":
                self.error("if condition must be bool", expr.cond)
            lines.append(f"if ({cond}) {{")
            self.gen_block_into(expr.then, lines)
            if expr.otherwise is not None:
                lines.append("} else {")
                if isinstance(expr.otherwise, ast.If):
                    self.gen_branch_stmt(expr.otherwise, lines)
                else:
                    self.gen_block_into(expr.otherwise, lines)
            lines.append("}")
            return
        if isinstance(expr, ast.Match):
            self.gen_match(expr, lines, target=None, target_type=None)
            return
        self.error("unsupported branch", expr)

    def gen_assign_from(self, lhs, target_type, expr, lines):
        if isinstance(expr, ast.Block):
            self.scopes.append({})
            for stmt in expr.stmts:
                self.gen_stmt(stmt, lines)
            if expr.tail is not None:
                self.gen_assign_from(lhs, target_type, expr.tail, lines)
            self.scopes.pop()
            return
        if isinstance(expr, ast.If):
            cond, typ = self.gen_expr(expr.cond)
            if typ != "bool":
                self.error("if condition must be bool", expr.cond)
            lines.append(f"if ({cond}) {{")
            self.gen_block_assign(lhs, target_type, expr.then, lines)
            if expr.otherwise is not None:
                lines.append("} else {")
                if isinstance(expr.otherwise, ast.If):
                    self.gen_assign_from(lhs, target_type, expr.otherwise, lines)
                else:
                    self.gen_block_assign(lhs, target_type, expr.otherwise, lines)
            lines.append("}")
            return
        if isinstance(expr, ast.Match):
            self.gen_match(expr, lines, target=lhs, target_type=target_type)
            return
        code, typ = self.gen_expr(expr, expected=target_type)
        self.check_assignable(target_type, typ, expr)
        lines.append(f"{lhs} = {self.cast(code, typ, target_type)};")

    def gen_block_assign(self, lhs, target_type, block, lines):
        self.scopes.append({})
        for stmt in block.stmts:
            self.gen_stmt(stmt, lines)
        if block.tail is not None:
            self.gen_assign_from(lhs, target_type, block.tail, lines)
        self.scopes.pop()

    def gen_match(self, expr, lines, target, target_type):
        code, typ = self.gen_expr(expr.scrutinee, expected=target_type)
        tmp = self.fresh("match")
        lines.append(f"{self.c_type(typ)} {tmp} = {code};")
        first = True
        for arm in expr.arms:
            cond, bindings = self.pattern_cond(arm.pattern, tmp, typ, expr)
            if cond is None:
                if first:
                    lines.append("{")
                else:
                    lines.append("} else {")
            else:
                keyword = "if" if first else "} else if"
                lines.append(f"{keyword} ({cond}) {{")
            self.scopes.append({})
            for bind_name, bind_type, bind_code in bindings:
                c_name = self.fresh(bind_name)
                lines.append(f"{self.c_type(bind_type)} {c_name} = {bind_code};")
                self.declare(bind_name, Var(c_name, bind_type, False), arm)
            if isinstance(arm.body, ast.Block):
                if target is not None:
                    self.gen_block_assign(target, target_type, arm.body, lines)
                else:
                    self.gen_block_into(arm.body, lines)
            elif target is not None:
                self.gen_assign_from(target, target_type, arm.body, lines)
            elif isinstance(arm.body, (ast.If, ast.Match)):
                self.gen_branch_stmt(arm.body, lines)
            else:
                arm_code, _ = self.gen_expr(arm.body)
                lines.append(f"(void)({arm_code});")
            self.scopes.pop()
            first = False
        if expr.arms:
            lines.append("}")

    def pattern_cond(self, pattern, tmp, typ, node):
        if pattern.kind == "wildcard":
            return None, []
        if pattern.kind == "bind":
            return None, [(pattern.bind, typ, tmp)]
        if pattern.kind == "or":
            conds = []
            for alt in pattern.alternatives:
                cond, bindings = self.pattern_cond(alt, tmp, typ, node)
                if bindings:
                    self.error("bindings are not allowed in '|' patterns", node)
                conds.append(cond or "true")
            return " || ".join(f"({c})" for c in conds), []
        if pattern.kind == "literal":
            if isinstance(pattern.value, str):
                return f"strcmp({tmp}, {json.dumps(pattern.value)}) == 0", []
            if isinstance(pattern.value, bool):
                return f"{tmp} == {'true' if pattern.value else 'false'}", []
            return f"{tmp} == {pattern.value}", []
        if pattern.kind == "variant":
            if not is_enum(typ):
                self.error("variant pattern needs an enum value", node)
            decl = self.enums[typ[1]]
            for vname, payload in decl.resolved_variants:
                if vname == pattern.value:
                    bindings = []
                    if pattern.bind and payload:
                        bindings.append((pattern.bind, payload,
                                         f"{tmp}.data.{vname}"))
                    return f"{tmp}.tag == BLOOD_{typ[1]}_{vname}", bindings
            self.error(f"enum {typ[1]} has no variant '{pattern.value}'", node)
        self.error("unsupported pattern", node)

    def promote(self, a, b):
        if a == b:
            return a
        if a in FLOAT_TYPES or b in FLOAT_TYPES:
            return "f64"
        return a if NUMERIC_RANK.get(a, 0) >= NUMERIC_RANK.get(b, 0) else b

    def gen_expr(self, expr, expected=None):
        if isinstance(expr, ast.Literal):
            return self.gen_literal(expr, expected)
        if isinstance(expr, ast.Ident):
            var = self.lookup(expr.name)
            if var is not None:
                code = f"(*{var.c_name})" if var.is_ptr else var.c_name
                return code, var.type
            if expr.name in self.consts:
                decl = self.consts[expr.name]
                return f"blood_const_{expr.name}", decl.resolved_type
            self.error(f"undefined name '{expr.name}'", expr)
        if isinstance(expr, ast.BinOp):
            return self.gen_binop(expr)
        if isinstance(expr, ast.Unary):
            code, typ = self.gen_expr(expr.expr)
            if expr.op == "!":
                if typ != "bool":
                    self.error("'!' needs a bool operand", expr)
                return f"(!{code})", "bool"
            if not is_num(typ):
                self.error(f"'{expr.op}' needs a numeric operand", expr)
            return f"({expr.op}{code})", typ
        if isinstance(expr, ast.Call):
            return self.gen_call(expr, expected)
        if isinstance(expr, ast.FieldAccess):
            return self.gen_field(expr)
        if isinstance(expr, ast.Index):
            obj_code, obj_type = self.gen_expr(expr.obj)
            idx_code, idx_type = self.gen_expr(expr.index)
            if not is_int(idx_type):
                self.error("index must be an integer", expr.index)
            if is_array(obj_type):
                return f"{obj_code}.data[{idx_code}]", obj_type[1]
            if obj_type == "str":
                return f"(uint8_t){obj_code}[{idx_code}]", "u8"
            self.error(f"cannot index {type_name(obj_type)}", expr)
        if isinstance(expr, ast.Slice):
            obj_code, obj_type = self.gen_expr(expr.obj)
            if not is_array(obj_type):
                self.error("slicing needs an array", expr)
            start = self.gen_expr(expr.start)[0] if expr.start else "0"
            end = self.gen_expr(expr.end)[0] if expr.end else f"{obj_code}.len"
            suffix = self.type_suffix(obj_type[1])
            return (f"blood_slice_array_{suffix}({obj_code}, {start}, {end})",
                    obj_type)
        if isinstance(expr, ast.ArrayLit):
            return self.gen_array_lit(expr, expected)
        if isinstance(expr, ast.StructLit):
            return self.gen_struct_lit(expr)
        if isinstance(expr, ast.VariantLit):
            return self.gen_variant_lit(expr, expected)
        if isinstance(expr, (ast.If, ast.Match, ast.Block)):
            self.error("if/match/block as a value is only supported in let, "
                       "assignment and return positions", expr)
        self.error(f"unsupported expression {type(expr).__name__}", expr)

    def gen_literal(self, expr, expected):
        if expr.kind == "int":
            typ = expr.suffix if expr.suffix in INT_TYPES else \
                (expected if is_int(expected) else "i64")
            suffix = "ULL" if typ in ("u64", "usize") else \
                ("LL" if typ in ("i64", "isize") else "")
            return f"{expr.value}{suffix}", typ
        if expr.kind == "float":
            return repr(expr.value), "f64"
        if expr.kind == "str":
            return json.dumps(expr.value, ensure_ascii=False), "str"
        if expr.kind == "bool":
            return ("true" if expr.value else "false"), "bool"
        if expr.kind == "void":
            return "0", "void"
        self.error("unsupported literal", expr)

    def gen_binop(self, expr):
        if expr.op in ("&&", "||"):
            left, lt = self.gen_expr(expr.left)
            right, rt = self.gen_expr(expr.right)
            if lt != "bool" or rt != "bool":
                self.error(f"'{expr.op}' needs bool operands", expr)
            return f"({left} {expr.op} {right})", "bool"
        left, lt = self.gen_expr(expr.left)
        right, rt = self.gen_expr(expr.right)
        if expr.op == "+" and lt == "str" and rt == "str":
            return f"blood_str_concat({left}, {right})", "str"
        if expr.op in ("==", "!=") and lt == "str" and rt == "str":
            cmp_code = f"strcmp({left}, {right}) == 0"
            return (f"({cmp_code})" if expr.op == "==" else f"(!({cmp_code}))"), "bool"
        if not (is_num(lt) and is_num(rt)):
            self.error(f"'{expr.op}' needs numeric operands, got "
                       f"{type_name(lt)} and {type_name(rt)}", expr)
        result = self.promote(lt, rt)
        if expr.op in ("==", "!=", "<", ">", "<=", ">="):
            return f"({left} {expr.op} {right})", "bool"
        if expr.op in ("&", "|", "^", "<<", ">>", "%"):
            if not (is_int(lt) and is_int(rt)):
                self.error(f"'{expr.op}' needs integer operands", expr)
            return f"({left} {expr.op} {right})", result
        return f"({left} {expr.op} {right})", result

    def gen_array_lit(self, expr, expected):
        if not expr.items:
            if is_array(expected):
                elem = expected[1]
                suffix = self.type_suffix(elem)
                self.array_elems.add(elem)
                return f"blood_make_array_{suffix}(NULL, 0)", expected
            self.error("cannot infer the element type of an empty array; "
                       "add a type annotation", expr)
        elem_expected = expected[1] if is_array(expected) else None
        codes = []
        elem_type = elem_expected
        for item in expr.items:
            code, typ = self.gen_expr(item, expected=elem_type)
            if elem_type is None:
                elem_type = typ
            else:
                self.check_assignable(elem_type, typ, item)
                code = self.cast(code, typ, elem_type)
            codes.append(code)
        self.array_elems.add(elem_type)
        suffix = self.type_suffix(elem_type)
        c_elem = self.c_type(elem_type)
        joined = ", ".join(codes)
        return (f"blood_make_array_{suffix}(({c_elem}[]){{{joined}}}, "
                f"{len(codes)})", ("array", elem_type))

    def gen_struct_lit(self, expr):
        if expr.name not in self.structs:
            self.error(f"unknown struct '{expr.name}'", expr)
        decl = self.structs[expr.name]
        given = dict(expr.fields)
        parts = []
        for fname, ftype in decl.resolved_fields:
            if fname not in given:
                self.error(f"missing field '{fname}' in {expr.name} literal", expr)
            code, typ = self.gen_expr(given[fname], expected=ftype)
            self.check_assignable(ftype, typ, given[fname])
            parts.append(f".{fname} = {self.cast(code, typ, ftype)}")
        extra = set(given) - {f for f, _ in decl.resolved_fields}
        if extra:
            self.error(f"unknown field(s) {sorted(extra)} in {expr.name} literal", expr)
        return f"(Blood_{expr.name}){{{', '.join(parts)}}}", ("struct", expr.name)

    def gen_variant_lit(self, expr, expected):
        enum_name = expr.enum_name
        if enum_name is None:
            if is_enum(expected):
                enum_name = expected[1]
            else:
                matches = [name for name, decl in self.enums.items()
                           if any(v == expr.variant for v, _ in decl.resolved_variants)]
                if len(matches) == 1:
                    enum_name = matches[0]
                else:
                    self.error(f"cannot infer which enum '.{expr.variant}' "
                               "belongs to; add a type annotation", expr)
        if enum_name not in self.enums:
            self.error(f"unknown enum '{enum_name}'", expr)
        decl = self.enums[enum_name]
        for vname, payload in decl.resolved_variants:
            if vname == expr.variant:
                if payload is None:
                    if expr.arg is not None:
                        self.error(f"variant {vname} takes no payload", expr)
                    return (f"(Blood_{enum_name}){{.tag = BLOOD_{enum_name}_{vname}}}",
                            ("enum", enum_name))
                if expr.arg is None:
                    self.error(f"variant {vname} needs a payload value", expr)
                code, typ = self.gen_expr(expr.arg, expected=payload)
                self.check_assignable(payload, typ, expr.arg)
                code = self.cast(code, typ, payload)
                return (f"(Blood_{enum_name}){{.tag = BLOOD_{enum_name}_{vname}, "
                        f".data.{vname} = {code}}}", ("enum", enum_name))
        self.error(f"enum {enum_name} has no variant '{expr.variant}'", expr)

    def gen_field(self, expr):
        if isinstance(expr.obj, ast.Ident) and self.lookup(expr.obj.name) is None \
                and expr.obj.name not in self.consts:
            self.error(f"undefined name '{expr.obj.name}'", expr.obj)
        obj_code, obj_type = self.gen_expr(expr.obj)
        if is_struct(obj_type):
            decl = self.structs[obj_type[1]]
            for fname, ftype in decl.resolved_fields:
                if fname == expr.name:
                    if self.is_ptr_expr(expr.obj):
                        return f"{self.lookup(expr.obj.name).c_name}->{fname}", ftype
                    return f"{obj_code}.{fname}", ftype
            self.error(f"struct {obj_type[1]} has no field '{expr.name}'", expr)
        if is_array(obj_type) and expr.name == "len":
            return f"{obj_code}.len", "i64"
        self.error(f"cannot access field '{expr.name}' on {type_name(obj_type)}", expr)

    def dotted_name(self, expr):
        parts = []
        while isinstance(expr, ast.FieldAccess):
            parts.append(expr.name)
            expr = expr.obj
        if isinstance(expr, ast.Ident):
            parts.append(expr.name)
            return ".".join(reversed(parts))
        return None

    def gen_call(self, expr, expected):
        func = expr.func
        if isinstance(func, ast.FieldAccess):
            method = func.name
            if method.startswith("to_") and method[3:] in C_TYPES and not expr.args:
                code, typ = self.gen_expr(func.obj)
                target = method[3:]
                if not is_num(typ):
                    self.error(f"cannot convert {type_name(typ)} with {method}()", expr)
                return f"({self.c_type(target)})({code})", target
            if method == "len" and not expr.args:
                code, typ = self.gen_expr(func.obj)
                if typ == "str":
                    return f"(int64_t)strlen({code})", "i64"
                if is_array(typ):
                    return f"{code}.len", "i64"
                self.error(f"len() is not available on {type_name(typ)}", expr)
            dotted = self.dotted_name(func)
            if dotted in ("std.println", "std.print", "io.println", "io.print"):
                return self.gen_print(expr, newline=dotted.endswith("println"))
            self.error(f"unsupported method call '.{method}()'", expr)
        if isinstance(func, ast.Ident):
            name = func.name
            if name in ("println", "print"):
                return self.gen_print(expr, newline=name == "println")
            if name in ("assert",):
                self.error("assert is a statement, not a function", expr)
            if name not in self.functions:
                self.error(f"undefined function '{name}'", func)
            decl = self.functions[name]
            if len(expr.args) != len(decl.resolved_params):
                self.error(f"{name} takes {len(decl.resolved_params)} argument(s), "
                           f"got {len(expr.args)}", expr)
            codes = []
            for arg, mut_arg, param, (pname, ptype, pmut) in zip(
                    expr.args, expr.mut_args, decl.params, decl.resolved_params):
                self.check_refinement(self.alias_of(param.type), arg)
                if pmut and (is_struct(ptype) or is_enum(ptype) or is_array(ptype)):
                    if not mut_arg:
                        self.error(f"parameter '{pname}' of {name} is mut; "
                                   f"pass it as 'mut <variable>'", arg)
                    if not isinstance(arg, ast.Ident):
                        self.error("a mut argument must be a variable", arg)
                    var = self.lookup(arg.name)
                    if var is None:
                        self.error(f"undefined variable '{arg.name}'", arg)
                    if not var.mut:
                        self.error(f"'{arg.name}' must be declared 'let mut' to "
                                   "pass it as mut", arg)
                    self.check_assignable(ptype, var.type, arg)
                    codes.append(var.c_name if var.is_ptr else f"&{var.c_name}")
                else:
                    code, typ = self.gen_expr(arg, expected=ptype)
                    self.check_assignable(ptype, typ, arg)
                    codes.append(self.cast(code, typ, ptype))
            return f"blood_fn_{name}({', '.join(codes)})", decl.resolved_ret
        self.error("unsupported call target", expr)

    def gen_print(self, expr, newline):
        if len(expr.args) != 1:
            self.error("print/println take exactly one argument", expr)
        code, typ = self.gen_expr(expr.args[0])
        nl = "\\n" if newline else ""
        if typ == "str":
            fmt = f"%s{nl}"
            return f'printf("{fmt}", {code})', "i32"
        if typ == "bool":
            return f'printf("%s{nl}", ({code}) ? "true" : "false")', "i32"
        if typ in FLOAT_TYPES:
            return f'printf("%g{nl}", (double)({code}))', "i32"
        if typ in ("u64", "usize"):
            return f'printf("%llu{nl}", (unsigned long long)({code}))', "i32"
        if is_int(typ):
            return f'printf("%lld{nl}", (long long)({code}))', "i32"
        self.error(f"cannot print a value of type {type_name(typ)}", expr)


def generate(program, filename=None, test_mode=False):
    return CodeGen(program, filename, test_mode).generate()
