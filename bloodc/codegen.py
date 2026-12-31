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


def is_tuple(t):
    return isinstance(t, tuple) and t[0] == "tuple"


def is_fn(t):
    return isinstance(t, tuple) and t[0] == "fn"


def is_closure(t):
    return isinstance(t, tuple) and t[0] == "closure"


def is_map(t):
    return isinstance(t, tuple) and t[0] == "map"


def type_name(t):
    if is_array(t):
        return f"[{type_name(t[1])}]"
    if is_struct(t) or is_enum(t):
        return t[1]
    if is_tuple(t):
        return "(" + ", ".join(type_name(x) for x in t[1]) + ")"
    if is_fn(t) or is_closure(t):
        return "fn(" + ", ".join(type_name(x) for x in t[1]) + ") -> " + type_name(t[2])
    if is_map(t):
        return f"Map<{type_name(t[1])}, {type_name(t[2])}>" 
    return str(t)


class Var:
    def __init__(self, c_name, type_, mut, is_ptr=False):
        self.c_name = c_name
        self.type = type_
        self.mut = mut
        self.is_ptr = is_ptr


class CodeGen:
    def __init__(self, program, filename=None, test_mode=False, target="native"):
        self.program = program
        self.filename = filename
        self.target = target
        self.test_mode = test_mode
        self.structs = {}
        self.enums = {}
        self.functions = {}
        self.consts = {}
        self.aliases = {}
        self.tests = []
        self.generic_structs = {}
        self.generic_enums = {}
        self.generic_fns = {}
        self.impls = {}
        self.instantiations = {}
        self.fn_types = set()
        self.closure_types = set()
        self.map_types = set()
        self.tuple_types = set()
        self.extra_bodies = []
        self.pending_bodies = []
        self.map_uses = set()
        self.filter_uses = set()
        self.fold_uses = set()
        self.map_env_uses = set()
        self.filter_env_uses = set()
        self.fold_env_uses = set()
        self.pred_env_uses = set()
        self.pred_uses = set()
        self.sum_uses = set()
        self.minmax_uses = set()
        self.slice_uses = set()
        self.array_elems = {'str'}
        self.counter = 0
        self.scopes = []
        self.loop_depth = 0
        self.loop_labels = []
        self.current_ret = "void"
        self.collect_decls()

    def suggest(self, name, candidates):
        import difflib
        close = difflib.get_close_matches(name, list(candidates), n=1, cutoff=0.6)
        return f"; did you mean '{close[0]}'?" if close else ""

    def visible_names(self):
        names = set(self.functions) | set(self.generic_fns) | set(self.consts)
        for scope in self.scopes:
            names |= set(scope)
        return names

    def error(self, message, node=None):
        raise BloodError(message, getattr(node, "line", None),
                         getattr(node, "col", None), self.filename)

    def fresh(self, prefix="v"):
        self.counter += 1
        return f"blood_{prefix}_{self.counter}"

    def push_loop(self, label):
        end = self.fresh("loop_end") if label else None
        cont = self.fresh("loop_cont") if label else None
        self.loop_labels.append((label, end, cont))
        self.loop_depth += 1
        return end, cont

    def pop_loop(self, lines, end, cont):
        if cont:
            lines.append(f"{cont}: ;")
        self.loop_depth -= 1
        self.loop_labels.pop()
        lines.append("}")
        if end:
            lines.append(f"{end}: ;")

    def collect_decls(self):
        for decl in self.program.decls:
            if isinstance(decl, ast.StructDecl):
                if decl.type_params:
                    self.generic_structs[decl.name] = decl
                elif decl.name in self.structs:
                    self.error(f"duplicate struct '{decl.name}'", decl)
                else:
                    self.structs[decl.name] = decl
            elif isinstance(decl, ast.EnumDecl):
                if decl.type_params:
                    self.generic_enums[decl.name] = decl
                elif decl.name in self.enums:
                    self.error(f"duplicate enum '{decl.name}'", decl)
                else:
                    self.enums[decl.name] = decl
            elif isinstance(decl, ast.FnDecl):
                if decl.type_params:
                    self.generic_fns[decl.name] = decl
                elif decl.name in self.functions:
                    self.error(f"duplicate function '{decl.name}'", decl)
                else:
                    self.functions[decl.name] = decl
            elif isinstance(decl, ast.ConstDecl):
                self.consts[decl.name] = decl
            elif isinstance(decl, ast.TypeAlias):
                self.aliases[decl.name] = decl
            elif isinstance(decl, ast.TestDecl):
                self.tests.append(decl)
            elif isinstance(decl, ast.ImplDecl):
                self.impls.setdefault(decl.name, []).extend(decl.methods)
            elif isinstance(decl, ast.ImportDecl):
                self.error("imports must be resolved before code generation", decl)
        self.generic_enums.setdefault("Option", ast.EnumDecl(
            name="Option", type_params=["T"],
            variants=[("Some", ast.TypeRef(name="T")), ("None", None)]))
        self.generic_enums.setdefault("Result", ast.EnumDecl(
            name="Result", type_params=["T", "E"],
            variants=[("Ok", ast.TypeRef(name="T")),
                      ("Err", ast.TypeRef(name="E"))]))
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

    def substitute(self, tref, subst, node=None):
        if tref is None:
            return "void"
        if tref.name in subst and not tref.args and tref.elem is None:
            return subst[tref.name]
        if tref.name == "slice":
            return ("array", self.substitute(tref.elem, subst, node))
        if tref.name == "tuple":
            result = ("tuple", tuple(self.substitute(a, subst, node)
                                     for a in tref.args))
            self.tuple_types.add(result)
            return result
        if tref.name == "fn":
            result = ("fn",
                      tuple(self.substitute(a, subst, node) for a in tref.args),
                      self.substitute(tref.elem, subst, node) if tref.elem else "void")
            self.fn_types.add(result)
            return result
        if tref.name == "Map" and len(tref.args) == 2:
            result = ("map", self.substitute(tref.args[0], subst, node),
                      self.substitute(tref.args[1], subst, node))
            self.map_types.add(result)
            return result
        if tref.name in self.generic_structs:
            args = tuple(self.substitute(a, subst, node) for a in tref.args)
            return self.instantiate_struct(tref.name, args, node)
        if tref.name in self.generic_enums:
            args = tuple(self.substitute(a, subst, node) for a in tref.args)
            return self.instantiate_enum(tref.name, args, node)
        return self.resolve_type(tref, node)

    def instantiate_struct(self, name, args, node=None):
        template = self.generic_structs[name]
        if len(args) != len(template.type_params):
            self.error(f"{name} takes {len(template.type_params)} type "
                       f"argument(s), got {len(args)}", node)
        mangled = name + "_" + "_".join(self.type_suffix(a) for a in args)
        if mangled not in self.structs:
            subst = dict(zip(template.type_params, args))
            decl = ast.StructDecl(name=mangled, fields=template.fields)
            decl.resolved_fields = [
                (fname, self.substitute(t, subst, node))
                for fname, t in template.fields]
            self.structs[mangled] = decl
            self.instantiations[mangled] = (name, args)
        return ("struct", mangled)

    def instantiate_enum(self, name, args, node=None):
        template = self.generic_enums[name]
        if len(args) != len(template.type_params):
            self.error(f"{name} takes {len(template.type_params)} type "
                       f"argument(s), got {len(args)}", node)
        mangled = name + "_" + "_".join(self.type_suffix(a) for a in args)
        if mangled not in self.enums:
            subst = dict(zip(template.type_params, args))
            decl = ast.EnumDecl(name=mangled, variants=template.variants)
            decl.resolved_variants = [
                (vname, self.substitute(t, subst, node) if t else None)
                for vname, t in template.variants]
            self.enums[mangled] = decl
            self.instantiations[mangled] = (name, args)
        return ("enum", mangled)

    def unify(self, tref, actual, type_params, subst, node=None):
        if tref is None:
            return
        if tref.name in type_params and not tref.args:
            if tref.name in subst and subst[tref.name] != actual:
                self.error(f"conflicting types for {tref.name}: "
                           f"{type_name(subst[tref.name])} and {type_name(actual)}",
                           node)
            subst[tref.name] = actual
            return
        if tref.name == "slice" and is_array(actual):
            self.unify(tref.elem, actual[1], type_params, subst, node)
            return
        if tref.name == "fn" and (is_fn(actual) or is_closure(actual)):
            for a, b in zip(tref.args, actual[1]):
                self.unify(a, b, type_params, subst, node)
            if tref.elem is not None:
                self.unify(tref.elem, actual[2], type_params, subst, node)
            return
        if tref.name == "tuple" and is_tuple(actual):
            for a, b in zip(tref.args, actual[1]):
                self.unify(a, b, type_params, subst, node)
            return
        if tref.name in self.generic_structs or tref.name in self.generic_enums:
            base, args = self.instantiations.get(actual[1], (None, ())) \
                if isinstance(actual, tuple) else (None, ())
            if base == tref.name:
                for a, b in zip(tref.args, args):
                    self.unify(a, b, type_params, subst, node)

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
        if name == "tuple":
            result = ("tuple", tuple(self.resolve_type(a, node) for a in tref.args))
            self.tuple_types.add(result)
            return result
        if name == "fn":
            result = ("fn",
                      tuple(self.resolve_type(a, node) for a in tref.args),
                      self.resolve_type(tref.elem, node) if tref.elem else "void")
            self.fn_types.add(result)
            return result
        if name == "Map" and len(tref.args) == 2:
            result = ("map", self.resolve_type(tref.args[0], node),
                      self.resolve_type(tref.args[1], node))
            self.map_types.add(result)
            return result
        if name in self.generic_structs:
            args = tuple(self.resolve_type(a, node) for a in tref.args)
            return self.instantiate_struct(name, args, tref)
        if name in self.generic_enums:
            args = tuple(self.resolve_type(a, node) for a in tref.args)
            return self.instantiate_enum(name, args, tref)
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
        if is_tuple(t):
            self.tuple_types.add(t)
            return "BloodTuple_" + "_".join(self.type_suffix(x) for x in t[1])
        if is_fn(t):
            self.fn_types.add(t)
            return "BloodFn_" + "_".join(
                [self.type_suffix(x) for x in t[1]] + [self.type_suffix(t[2])])
        if is_closure(t):
            self.closure_types.add(t)
            return "BloodClosure_" + "_".join(
                [self.type_suffix(x) for x in t[1]] + [self.type_suffix(t[2])])
        if is_map(t):
            self.map_types.add(t)
            self.array_elems.add(t[1])
            self.array_elems.add(t[2])
            return f"BloodMap_{self.type_suffix(t[1])}_{self.type_suffix(t[2])}" 
        return C_TYPES[t]

    def type_suffix(self, t):
        if is_array(t):
            return "array_" + self.type_suffix(t[1])
        if is_struct(t) or is_enum(t):
            return t[1]
        if is_tuple(t):
            return "tuple_" + "_".join(self.type_suffix(x) for x in t[1])
        if is_fn(t):
            return "fn_" + "_".join(
                [self.type_suffix(x) for x in t[1]] + [self.type_suffix(t[2])])
        if is_closure(t):
            return "closure_" + "_".join(
                [self.type_suffix(x) for x in t[1]] + [self.type_suffix(t[2])])
        if is_map(t):
            return f"map_{self.type_suffix(t[1])}_{self.type_suffix(t[2])}" 
        return t

    def generate(self):
        consts_code = self.gen_consts()
        bodies = []
        for decl in self.program.decls:
            if isinstance(decl, ast.FnDecl) and decl.name != "main" \
                    and not decl.type_params:
                bodies.append(self.gen_function(decl))
        main_decl = self.functions.get("main")
        if self.test_mode:
            bodies.append(self.gen_test_main())
        elif main_decl is not None:
            bodies.append(self.gen_function(main_decl, is_main=True))
        else:
            self.error("no 'main' function found (use --test to run test blocks)")

        while self.pending_bodies:
            bodies.append(self.gen_function(self.pending_bodies.pop(0)))
        bodies = self.extra_bodies + bodies
        parts = [self.prelude()]
        parts.append(self.gen_type_decls())
        parts.append(self.gen_fn_tuple_typedefs())
        parts.append(self.gen_array_typedefs())
        parts.append(self.gen_array_helpers())
        parts.append(self.gen_stdlib_helpers())
        parts.append(self.gen_prototypes())
        parts.append(consts_code)
        parts.extend(bodies)
        return "\n\n".join(p for p in parts if p) + "\n"

    def prelude(self):
        if self.target == "wasm":
            from .wasm_shim import WASM_SHIM
            helpers = self.prelude_native()
            marker = "#include <time.h>\n"
            return WASM_SHIM + helpers.split(marker, 1)[1]
        return self.prelude_native()

    def prelude_native(self):
        return """#define _POSIX_C_SOURCE 200809L
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <time.h>

static int blood_argc;
static char** blood_argv;
static const char* blood_read_file(const char* path) {
    FILE* f = fopen(path, "rb");
    if (!f) return "";
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    char* buf = (char*)malloc((size_t)size + 1);
    size_t read = fread(buf, 1, (size_t)size, f);
    buf[read] = '\\0';
    fclose(f);
    return buf;
}
static bool blood_write_file(const char* path, const char* content) {
    FILE* f = fopen(path, "wb");
    if (!f) return false;
    fputs(content, f);
    fclose(f);
    return true;
}
static const char* blood_input_line(void) {
    char* line = NULL;
    size_t cap = 0;
    ssize_t n = getline(&line, &cap, stdin);
    if (n < 0) return "";
    while (n > 0 && (line[n - 1] == '\\n' || line[n - 1] == '\\r')) line[--n] = '\\0';
    return line;
}
static const char* blood_str_upper(const char* s) {
    char* out = strdup(s);
    for (char* p = out; *p; p++) if (*p >= 'a' && *p <= 'z') *p -= 32;
    return out;
}
static const char* blood_str_lower(const char* s) {
    char* out = strdup(s);
    for (char* p = out; *p; p++) if (*p >= 'A' && *p <= 'Z') *p += 32;
    return out;
}
static const char* blood_str_trim(const char* s) {
    while (*s == ' ' || *s == '\\t' || *s == '\\n' || *s == '\\r') s++;
    size_t len = strlen(s);
    while (len > 0 && (s[len - 1] == ' ' || s[len - 1] == '\\t' ||
           s[len - 1] == '\\n' || s[len - 1] == '\\r')) len--;
    char* out = (char*)malloc(len + 1);
    memcpy(out, s, len);
    out[len] = '\\0';
    return out;
}
static uint64_t blood_hash_str(const char* s) {
    uint64_t h = 1469598103934665603ULL;
    while (*s) { h ^= (uint64_t)(unsigned char)*s++; h *= 1099511628211ULL; }
    return h;
}
static uint64_t blood_hash_i64(int64_t value) {
    uint64_t x = (uint64_t)value + 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}
static const char* blood_to_str_i64(int64_t value) {
    char* buf = (char*)malloc(32);
    snprintf(buf, 32, "%lld", (long long)value);
    return buf;
}
static const char* blood_to_str_f64(double value) {
    char* buf = (char*)malloc(64);
    snprintf(buf, 64, "%g", value);
    return buf;
}
static const char* blood_str_replace(const char* s, const char* from, const char* to) {
    if (!*from) return strdup(s);
    size_t from_len = strlen(from), to_len = strlen(to);
    size_t count = 0;
    const char* p = s;
    while ((p = strstr(p, from)) != NULL) { count++; p += from_len; }
    char* out = (char*)malloc(strlen(s) + count * to_len + 1);
    char* w = out;
    p = s;
    const char* hit;
    while ((hit = strstr(p, from)) != NULL) {
        memcpy(w, p, (size_t)(hit - p));
        w += hit - p;
        memcpy(w, to, to_len);
        w += to_len;
        p = hit + from_len;
    }
    strcpy(w, p);
    return out;
}
static const char* blood_chr(int64_t code) {
    char* out = (char*)malloc(2);
    out[0] = (char)code;
    out[1] = '\\0';
    return out;
}
static bool blood_str_starts_with(const char* s, const char* prefix) {
    return strncmp(s, prefix, strlen(prefix)) == 0;
}
static bool blood_str_ends_with(const char* s, const char* suffix) {
    size_t ls = strlen(s), lx = strlen(suffix);
    return ls >= lx && strcmp(s + ls - lx, suffix) == 0;
}

static const char* blood_str_concat(const char* a, const char* b) {
    size_t la = strlen(a), lb = strlen(b);
    char* out = (char*)malloc(la + lb + 1);
    memcpy(out, a, la);
    memcpy(out + la, b, lb + 1);
    return out;
}

static const char* blood_str_repeat(const char* s, int64_t n) {
    if (n <= 0) return "";
    size_t len = strlen(s);
    char* out = (char*)malloc(len * (size_t)n + 1);
    for (int64_t i = 0; i < n; i++) memcpy(out + len * (size_t)i, s, len);
    out[len * (size_t)n] = '\\0';
    return out;
}
static const char* blood_str_pad(const char* s, int64_t width, const char* pad, bool left) {
    int64_t len = (int64_t)strlen(s);
    if (len >= width || !*pad) return strdup(s);
    int64_t need = width - len;
    char* out = (char*)malloc((size_t)width + 1);
    size_t plen = strlen(pad);
    if (left) {
        for (int64_t i = 0; i < need; i++) out[i] = pad[i % (int64_t)plen];
        strcpy(out + need, s);
    } else {
        strcpy(out, s);
        for (int64_t i = 0; i < need; i++) out[len + i] = pad[i % (int64_t)plen];
        out[width] = '\\0';
    }
    return out;
}
static int64_t blood_str_index_of(const char* s, const char* sub) {
    const char* hit = strstr(s, sub);
    return hit ? (int64_t)(hit - s) : -1;
}
static const char* blood_b64_encode(const char* s) {
    static const char* tbl = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    size_t len = strlen(s);
    char* out = (char*)malloc(((len + 2) / 3) * 4 + 1);
    size_t o = 0;
    for (size_t i = 0; i < len; i += 3) {
        int rem = (int)(len - i > 3 ? 3 : len - i);
        unsigned v = (unsigned)(unsigned char)s[i] << 16;
        if (rem > 1) v |= (unsigned)(unsigned char)s[i+1] << 8;
        if (rem > 2) v |= (unsigned)(unsigned char)s[i+2];
        out[o++] = tbl[(v >> 18) & 63];
        out[o++] = tbl[(v >> 12) & 63];
        out[o++] = rem > 1 ? tbl[(v >> 6) & 63] : '=';
        out[o++] = rem > 2 ? tbl[v & 63] : '=';
    }
    out[o] = '\\0';
    return out;
}
static const char* blood_b64_decode(const char* s) {
    size_t len = strlen(s);
    char* out = (char*)malloc(len + 1);
    size_t o = 0;
    int val = 0, bits = -8;
    for (size_t i = 0; i < len; i++) {
        char c = s[i];
        int d;
        if (c >= 'A' && c <= 'Z') d = c - 'A';
        else if (c >= 'a' && c <= 'z') d = c - 'a' + 26;
        else if (c >= '0' && c <= '9') d = c - '0' + 52;
        else if (c == '+') d = 62;
        else if (c == '/') d = 63;
        else if (c == '=') break;
        else continue;
        val = (val << 6) | d;
        bits += 6;
        if (bits >= 0) { out[o++] = (char)((val >> bits) & 0xFF); bits -= 8; }
    }
    out[o] = '\\0';
    return out;
}
static const char* blood_json_escape(const char* s) {
    char* out = (char*)malloc(strlen(s) * 6 + 3);
    char* w = out;
    *w++ = '"';
    for (const char* p = s; *p; p++) {
        unsigned char c = (unsigned char)*p;
        if (c == '"') { *w++ = '\\\\'; *w++ = '"'; }
        else if (c == '\\\\') { *w++ = '\\\\'; *w++ = '\\\\'; }
        else if (c == '\\n') { *w++ = '\\\\'; *w++ = 'n'; }
        else if (c == '\\t') { *w++ = '\\\\'; *w++ = 't'; }
        else if (c == '\\r') { *w++ = '\\\\'; *w++ = 'r'; }
        else if (c < 0x20) { const char* hex = "0123456789abcdef"; *w++ = '\\\\'; *w++ = 'u'; *w++ = '0'; *w++ = '0'; *w++ = hex[c >> 4]; *w++ = hex[c & 15]; }
        else *w++ = (char)c;
    }
    *w++ = '"';
    *w = '\\0';
    return out;
}
static const char* blood_path_basename(const char* path) {
    const char* slash = NULL;
    for (const char* p = path; *p; p++) if (*p == '/') slash = p;
    return slash ? slash + 1 : path;
}
static const char* blood_path_dirname(const char* path) {
    const char* slash = NULL;
    for (const char* p = path; *p; p++) if (*p == '/') slash = p;
    if (!slash) return ".";
    if (slash == path) return "/";
    size_t len = (size_t)(slash - path);
    char* out = (char*)malloc(len + 1);
    memcpy(out, path, len);
    out[len] = '\\0';
    return out;
}
static const char* blood_path_extension(const char* path) {
    const char* base = blood_path_basename(path);
    const char* dot = NULL;
    for (const char* p = base; *p; p++) if (*p == '.') dot = p;
    return (dot && dot != base) ? dot + 1 : "";
}
static int64_t blood_gcd(int64_t a, int64_t b) {
    if (a < 0) a = -a;
    if (b < 0) b = -b;
    while (b) { int64_t t = a % b; a = b; b = t; }
    return a;
}
static void blood_assert_fail(const char* file, int line) {
    fprintf(stderr, "assertion failed at %s:%d\\n", file, line);
    exit(1);
}"""

    def gen_fn_tuple_typedefs(self):
        out = []
        for t in sorted(self.tuple_types, key=lambda x: len(str(x))):
            fields = " ".join(f"{self.c_type(x)} _{i};"
                              for i, x in enumerate(t[1]))
            out.append(f"typedef struct {{ {fields} }} {self.c_type(t)};")
        for t in sorted(self.fn_types, key=lambda x: len(str(x))):
            params = ", ".join(self.c_type(x) for x in t[1]) or "void"
            out.append(f"typedef {self.c_type(t[2])} (*{self.c_type(t)})({params});")
        for t in sorted(self.closure_types, key=lambda x: len(str(x))):
            params = ", ".join(["void*"] + [self.c_type(x) for x in t[1]])
            out.append(
                f"typedef struct {{ {self.c_type(t[2])} (*fn)({params}); "
                f"void* env; }} {self.c_type(t)};")
        for t in sorted(self.map_types, key=lambda x: len(str(x))):
            ks, vs = self.type_suffix(t[1]), self.type_suffix(t[2])
            out.append(
                f"typedef struct {{ {self.c_type(t[1])} key; "
                f"{self.c_type(t[2])} value; bool used; }} "
                f"BloodMapEntry_{ks}_{vs};")
            out.append(
                f"typedef struct {{ BloodMapEntry_{ks}_{vs}* entries; "
                f"int64_t len; int64_t cap; }} {self.c_type(t)};")
        return "\n".join(out)

    def gen_stdlib_helpers(self):
        out = []
        self.array_elems.add("str")
        out.append("""static BloodArray_str blood_args(void) {
    return blood_make_array_str((const char**)blood_argv, blood_argc);
}
static BloodArray_str blood_str_split(const char* s, const char* sep) {
    BloodArray_str out;
    out.len = 0;
    out.data = (const char**)malloc(sizeof(const char*) * 16);
    int64_t cap = 16;
    size_t sep_len = strlen(sep);
    const char* start = s;
    while (true) {
        const char* hit = sep_len ? strstr(start, sep) : NULL;
        size_t len = hit ? (size_t)(hit - start) : strlen(start);
        char* piece = (char*)malloc(len + 1);
        memcpy(piece, start, len);
        piece[len] = '\\0';
        if (out.len == cap) {
            cap *= 2;
            out.data = (const char**)realloc(out.data, sizeof(const char*) * (size_t)cap);
        }
        out.data[out.len++] = piece;
        if (!hit) break;
        start = hit + sep_len;
    }
    return out;
}""")
        out.append("""static const char* blood_str_join(BloodArray_str arr, const char* sep) {
    size_t total = 1;
    for (int64_t i = 0; i < arr.len; i++) total += strlen(arr.data[i]) + strlen(sep);
    char* out = (char*)malloc(total);
    out[0] = '\\0';
    for (int64_t i = 0; i < arr.len; i++) {
        if (i) { size_t l = strlen(out); memcpy(out + l, sep, strlen(sep) + 1); }
        { size_t l = strlen(out); memcpy(out + l, arr.data[i], strlen(arr.data[i]) + 1); }
    }
    return out;
}""")
        out.append("""static BloodArray_str blood_str_split_whitespace(const char* s) {
    BloodArray_str out;
    out.len = 0;
    out.data = (const char**)malloc(sizeof(const char*) * 16);
    int64_t cap = 16;
    const char* p = s;
    while (*p) {
        while (*p == ' ' || *p == '\\t' || *p == '\\n' || *p == '\\r') p++;
        if (!*p) break;
        const char* start = p;
        while (*p && *p != ' ' && *p != '\\t' && *p != '\\n' && *p != '\\r') p++;
        size_t len = (size_t)(p - start);
        char* piece = (char*)malloc(len + 1);
        memcpy(piece, start, len);
        piece[len] = '\\0';
        if (out.len == cap) {
            cap *= 2;
            out.data = (const char**)realloc(out.data, sizeof(const char*) * (size_t)cap);
        }
        out.data[out.len++] = piece;
    }
    return out;
}""")
        for elem in sorted(self.array_elems, key=lambda x: str(x)):
            suffix = self.type_suffix(elem)
            c_elem = self.c_type(elem)
            eq = f"strcmp(arr.data[i], value) == 0" if elem == "str" \
                else "arr.data[i] == value" if is_num(elem) or elem == "bool" \
                else f"memcmp(&arr.data[i], &value, sizeof({c_elem})) == 0"
            cmp_expr = "strcmp(a, b)" if elem == "str" else "(*a > *b) - (*a < *b)"
            cmp_args = "const char* const* a, const char* const* b" if elem == "str" \
                else f"const {c_elem}* a, const {c_elem}* b"
            cmp_body = "return strcmp(*a, *b);" if elem == "str" \
                else "return (*a > *b) - (*a < *b);" if is_num(elem) \
                else "return 0;"
            out.append(f"""static void blood_push_{suffix}(BloodArray_{suffix}* arr, {c_elem} value) {{
    arr->data = ({c_elem}*)realloc(arr->data, sizeof({c_elem}) * (size_t)(arr->len + 1));
    arr->data[arr->len++] = value;
}}
static {c_elem} blood_pop_{suffix}(BloodArray_{suffix}* arr) {{
    return arr->len > 0 ? arr->data[--arr->len] : ({c_elem}){{0}};
}}
static bool blood_contains_{suffix}(BloodArray_{suffix} arr, {c_elem} value) {{
    for (int64_t i = 0; i < arr.len; i++) if ({eq}) return true;
    return false;
}}
static void blood_reverse_{suffix}(BloodArray_{suffix}* arr) {{
    for (int64_t i = 0, j = arr->len - 1; i < j; i++, j--) {{
        {c_elem} tmp = arr->data[i];
        arr->data[i] = arr->data[j];
        arr->data[j] = tmp;
    }}
}}
static int blood_cmp_{suffix}(const void* pa, const void* pb) {{
    {cmp_args.replace('a,', 'a = (const void*)pa,').replace('b', 'b = (const void*)pb', 1) if False else ''}
    const {c_elem}* a = (const {c_elem}*)pa;
    const {c_elem}* b = (const {c_elem}*)pb;
    {cmp_body}
}}
static void blood_sort_{suffix}(BloodArray_{suffix}* arr) {{
    qsort(arr->data, (size_t)arr->len, sizeof({c_elem}), blood_cmp_{suffix});
}}""")
        for elem, ret in sorted(self.map_uses, key=lambda x: str(x)):
            es, rs = self.type_suffix(elem), self.type_suffix(ret)
            fn_t = ("fn", (elem,), ret)
            out.append(f"""static BloodArray_{rs} blood_map_{es}_{rs}(BloodArray_{es} arr, {self.c_type(fn_t)} f) {{
    BloodArray_{rs} out;
    out.len = arr.len;
    out.data = ({self.c_type(ret)}*)malloc(sizeof({self.c_type(ret)}) * (size_t)(arr.len > 0 ? arr.len : 1));
    for (int64_t i = 0; i < arr.len; i++) out.data[i] = f(arr.data[i]);
    return out;
}}""")
        for elem in sorted(self.filter_uses, key=lambda x: str(x)):
            es = self.type_suffix(elem)
            fn_t = ("fn", (elem,), "bool")
            out.append(f"""static BloodArray_{es} blood_filter_{es}(BloodArray_{es} arr, {self.c_type(fn_t)} f) {{
    BloodArray_{es} out;
    out.len = 0;
    out.data = ({self.c_type(elem)}*)malloc(sizeof({self.c_type(elem)}) * (size_t)(arr.len > 0 ? arr.len : 1));
    for (int64_t i = 0; i < arr.len; i++) if (f(arr.data[i])) out.data[out.len++] = arr.data[i];
    return out;
}}""")
        for elem, acc in sorted(self.fold_uses, key=lambda x: str(x)):
            es, acs = self.type_suffix(elem), self.type_suffix(acc)
            fn_t = ("fn", (acc, elem), acc)
            out.append(f"""static {self.c_type(acc)} blood_fold_{es}_{acs}(BloodArray_{es} arr, {self.c_type(acc)} init, {self.c_type(fn_t)} f) {{
    {self.c_type(acc)} acc = init;
    for (int64_t i = 0; i < arr.len; i++) acc = f(acc, arr.data[i]);
    return acc;
}}""")
        for elem, ret in sorted(self.map_env_uses, key=lambda x: str(x)):
            es, rs = self.type_suffix(elem), self.type_suffix(ret)
            cl = ("closure", (elem,), ret)
            out.append(f"""static BloodArray_{rs} blood_map_env_{es}_{rs}(BloodArray_{es} arr, {self.c_type(cl)} f) {{
    BloodArray_{rs} out;
    out.len = arr.len;
    out.data = ({self.c_type(ret)}*)malloc(sizeof({self.c_type(ret)}) * (size_t)(arr.len > 0 ? arr.len : 1));
    for (int64_t i = 0; i < arr.len; i++) out.data[i] = f.fn(f.env, arr.data[i]);
    return out;
}}""")
        for elem in sorted(self.filter_env_uses, key=lambda x: str(x)):
            es = self.type_suffix(elem)
            cl = ("closure", (elem,), "bool")
            out.append(f"""static BloodArray_{es} blood_filter_env_{es}(BloodArray_{es} arr, {self.c_type(cl)} f) {{
    BloodArray_{es} out;
    out.len = 0;
    out.data = ({self.c_type(elem)}*)malloc(sizeof({self.c_type(elem)}) * (size_t)(arr.len > 0 ? arr.len : 1));
    for (int64_t i = 0; i < arr.len; i++) if (f.fn(f.env, arr.data[i])) out.data[out.len++] = arr.data[i];
    return out;
}}""")
        for elem, acc in sorted(self.fold_env_uses, key=lambda x: str(x)):
            es, acs = self.type_suffix(elem), self.type_suffix(acc)
            cl = ("closure", (acc, elem), acc)
            out.append(f"""static {self.c_type(acc)} blood_fold_env_{es}_{acs}(BloodArray_{es} arr, {self.c_type(acc)} init, {self.c_type(cl)} f) {{
    {self.c_type(acc)} acc = init;
    for (int64_t i = 0; i < arr.len; i++) acc = f.fn(f.env, acc, arr.data[i]);
    return acc;
}}""")
        for elem in sorted(self.pred_uses, key=lambda x: str(x)):
            es = self.type_suffix(elem)
            fn_t = ("fn", (elem,), "bool")
            out.append(f"""static bool blood_any_{es}(BloodArray_{es} arr, {self.c_type(fn_t)} f) {{
    for (int64_t i = 0; i < arr.len; i++) if (f(arr.data[i])) return true;
    return false;
}}
static bool blood_all_{es}(BloodArray_{es} arr, {self.c_type(fn_t)} f) {{
    for (int64_t i = 0; i < arr.len; i++) if (!f(arr.data[i])) return false;
    return true;
}}
static int64_t blood_count_{es}(BloodArray_{es} arr, {self.c_type(fn_t)} f) {{
    int64_t n = 0;
    for (int64_t i = 0; i < arr.len; i++) if (f(arr.data[i])) n++;
    return n;
}}""")
        for elem in sorted(self.pred_env_uses, key=lambda x: str(x)):
            es = self.type_suffix(elem)
            cl = ("closure", (elem,), "bool")
            out.append(f"""static bool blood_any_env_{es}(BloodArray_{es} arr, {self.c_type(cl)} f) {{
    for (int64_t i = 0; i < arr.len; i++) if (f.fn(f.env, arr.data[i])) return true;
    return false;
}}
static bool blood_all_env_{es}(BloodArray_{es} arr, {self.c_type(cl)} f) {{
    for (int64_t i = 0; i < arr.len; i++) if (!f.fn(f.env, arr.data[i])) return false;
    return true;
}}
static int64_t blood_count_env_{es}(BloodArray_{es} arr, {self.c_type(cl)} f) {{
    int64_t n = 0;
    for (int64_t i = 0; i < arr.len; i++) if (f.fn(f.env, arr.data[i])) n++;
    return n;
}}""")
        for elem in sorted(self.sum_uses, key=lambda x: str(x)):
            es = self.type_suffix(elem)
            out.append(f"""static {self.c_type(elem)} blood_sum_{es}(BloodArray_{es} arr) {{
    {self.c_type(elem)} total = 0;
    for (int64_t i = 0; i < arr.len; i++) total += arr.data[i];
    return total;
}}""")
        for elem in sorted(self.minmax_uses, key=lambda x: str(x)):
            es = self.type_suffix(elem)
            lt = "strcmp(arr.data[i], best) < 0" if elem == "str" else "arr.data[i] < best"
            gt = "strcmp(arr.data[i], best) > 0" if elem == "str" else "arr.data[i] > best"
            zero = '""' if elem == "str" else "0"
            out.append(f"""static {self.c_type(elem)} blood_min_{es}(BloodArray_{es} arr) {{
    if (arr.len == 0) return {zero};
    {self.c_type(elem)} best = arr.data[0];
    for (int64_t i = 1; i < arr.len; i++) if ({lt}) best = arr.data[i];
    return best;
}}
static {self.c_type(elem)} blood_max_{es}(BloodArray_{es} arr) {{
    if (arr.len == 0) return {zero};
    {self.c_type(elem)} best = arr.data[0];
    for (int64_t i = 1; i < arr.len; i++) if ({gt}) best = arr.data[i];
    return best;
}}""")
        for elem in sorted(self.slice_uses, key=lambda x: str(x)):
            es = self.type_suffix(elem)
            out.append(f"""static BloodArray_{es} blood_take_{es}(BloodArray_{es} arr, int64_t n) {{
    if (n < 0) n = 0;
    if (n > arr.len) n = arr.len;
    BloodArray_{es} out;
    out.len = n;
    out.data = ({self.c_type(elem)}*)malloc(sizeof({self.c_type(elem)}) * (size_t)(n > 0 ? n : 1));
    for (int64_t i = 0; i < n; i++) out.data[i] = arr.data[i];
    return out;
}}
static BloodArray_{es} blood_drop_{es}(BloodArray_{es} arr, int64_t n) {{
    if (n < 0) n = 0;
    if (n > arr.len) n = arr.len;
    BloodArray_{es} out;
    out.len = arr.len - n;
    out.data = ({self.c_type(elem)}*)malloc(sizeof({self.c_type(elem)}) * (size_t)(out.len > 0 ? out.len : 1));
    for (int64_t i = 0; i < out.len; i++) out.data[i] = arr.data[n + i];
    return out;
}}
static BloodArray_{es} blood_reversed_{es}(BloodArray_{es} arr) {{
    BloodArray_{es} out;
    out.len = arr.len;
    out.data = ({self.c_type(elem)}*)malloc(sizeof({self.c_type(elem)}) * (size_t)(arr.len > 0 ? arr.len : 1));
    for (int64_t i = 0; i < arr.len; i++) out.data[i] = arr.data[arr.len - 1 - i];
    return out;
}}""")
        for t in sorted(self.map_types, key=lambda x: str(x)):
            key_t, val_t = t[1], t[2]
            ks, vs = self.type_suffix(key_t), self.type_suffix(val_t)
            name = f"{ks}_{vs}"
            if key_t == "str":
                hash_expr = "blood_hash_str(key)"
                eq_expr = "strcmp(m->entries[i].key, key) == 0"
            else:
                hash_expr = "blood_hash_i64((int64_t)key)"
                eq_expr = "m->entries[i].key == key"
            self.array_elems.add(key_t)
            self.array_elems.add(val_t)
            out.append(f"""static {self.c_type(t)} blood_map_new_{name}(void) {{
    {self.c_type(t)} m;
    m.cap = 16;
    m.len = 0;
    m.entries = (BloodMapEntry_{name}*)calloc((size_t)m.cap, sizeof(BloodMapEntry_{name}));
    return m;
}}
static int64_t blood_map_slot_{name}({self.c_type(t)}* m, {self.c_type(key_t)} key) {{
    int64_t mask = m->cap - 1;
    int64_t i = (int64_t)({hash_expr} & (uint64_t)mask);
    while (m->entries[i].used && !({eq_expr})) i = (i + 1) & mask;
    return i;
}}
static void blood_map_grow_{name}({self.c_type(t)}* m) {{
    BloodMapEntry_{name}* old = m->entries;
    int64_t old_cap = m->cap;
    m->cap *= 2;
    m->entries = (BloodMapEntry_{name}*)calloc((size_t)m->cap, sizeof(BloodMapEntry_{name}));
    m->len = 0;
    for (int64_t j = 0; j < old_cap; j++) if (old[j].used) {{
        int64_t i = blood_map_slot_{name}(m, old[j].key);
        m->entries[i] = old[j];
        m->len++;
    }}
    free(old);
}}
static void blood_map_set_{name}({self.c_type(t)}* m, {self.c_type(key_t)} key, {self.c_type(val_t)} value) {{
    if ((m->len + 1) * 10 > m->cap * 7) blood_map_grow_{name}(m);
    int64_t i = blood_map_slot_{name}(m, key);
    if (!m->entries[i].used) {{ m->entries[i].used = true; m->entries[i].key = key; m->len++; }}
    m->entries[i].value = value;
}}
static bool blood_map_has_{name}({self.c_type(t)}* m, {self.c_type(key_t)} key) {{
    return m->entries[blood_map_slot_{name}(m, key)].used;
}}
static {self.c_type(val_t)} blood_map_get_or_{name}({self.c_type(t)}* m, {self.c_type(key_t)} key, {self.c_type(val_t)} fallback) {{
    int64_t i = blood_map_slot_{name}(m, key);
    return m->entries[i].used ? m->entries[i].value : fallback;
}}
static bool blood_map_remove_{name}({self.c_type(t)}* m, {self.c_type(key_t)} key) {{
    int64_t i = blood_map_slot_{name}(m, key);
    if (!m->entries[i].used) return false;
    BloodMapEntry_{name}* old = m->entries;
    int64_t old_cap = m->cap;
    m->entries = (BloodMapEntry_{name}*)calloc((size_t)m->cap, sizeof(BloodMapEntry_{name}));
    m->len = 0;
    for (int64_t j = 0; j < old_cap; j++) if (old[j].used && j != i) {{
        int64_t slot = blood_map_slot_{name}(m, old[j].key);
        m->entries[slot] = old[j];
        m->len++;
    }}
    free(old);
    return true;
}}
static BloodArray_{ks} blood_map_keys_{name}({self.c_type(t)}* m) {{
    BloodArray_{ks} out;
    out.len = 0;
    out.data = ({self.c_type(key_t)}*)malloc(sizeof({self.c_type(key_t)}) * (size_t)(m->len > 0 ? m->len : 1));
    for (int64_t i = 0; i < m->cap; i++) if (m->entries[i].used) out.data[out.len++] = m->entries[i].key;
    return out;
}}
static BloodArray_{vs} blood_map_values_{name}({self.c_type(t)}* m) {{
    BloodArray_{vs} out;
    out.len = 0;
    out.data = ({self.c_type(val_t)}*)malloc(sizeof({self.c_type(val_t)}) * (size_t)(m->len > 0 ? m->len : 1));
    for (int64_t i = 0; i < m->cap; i++) if (m->entries[i].used) out.data[out.len++] = m->entries[i].value;
    return out;
}}""")
        return "\n\n".join(out)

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
            prefix = '__attribute__((export_name("main"))) ' if self.target == "wasm" else ""
            return prefix + "int main(int argc, char** argv)"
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
        lines = [("__attribute__((export_name(\"main\"))) " if self.target == "wasm" else "") + "int main(int argc, char** argv) {", "    blood_argc = argc; blood_argv = argv;"]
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
        self.in_main = is_main
        for pname, ptype, mut in decl.resolved_params:
            is_ptr = mut and (is_struct(ptype) or is_enum(ptype) or is_array(ptype))
            self.declare(pname, Var(f"blood_p_{pname}", ptype, mut, is_ptr), decl)
        body_lines = []
        if is_main:
            body_lines.append("blood_argc = argc; blood_argv = argv;")
            body_lines.append("srand((unsigned)time(NULL));")
        self.gen_block_into(decl.body, body_lines, tail_as_return=True)
        if is_main:
            body_lines.append("return 0;")
        elif decl.resolved_ret != "void":
            body_lines.append(f"return {self.zero_value(decl.resolved_ret)};")
        signature = self.fn_signature(decl, is_main)
        indented = "\n".join("    " + line if line else line
                             for line in "\n".join(body_lines).split("\n"))
        return f"{signature} {{\n{indented}\n}}"

    def zero_value(self, t):
        if t == "str":
            return '""'
        if is_fn(t):
            return "NULL"
        if is_num(t) or t == "bool":
            return "0"
        return f"({self.c_type(t)}){{0}}"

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
        if isinstance(expr, ast.Try):
            tmp = self.fresh("ret")
            lines.append(f"{self.c_type(self.current_ret)} {tmp};")
            self.gen_try_assign(tmp, self.current_ret, expr, lines)
            lines.append(f"return {tmp};")
            return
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
                "/": lambda: (a // b if isinstance(a, int) and isinstance(b, int) else a / b) if b else None, "%": lambda: a % b if b else None,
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
            if stmt.names:
                code, typ = self.gen_expr(stmt.value)
                if not is_tuple(typ) or len(typ[1]) != len(stmt.names):
                    self.error("destructuring needs a tuple with "
                               f"{len(stmt.names)} element(s)", stmt)
                tmp = self.fresh("destructure")
                lines.append(f"{self.c_type(typ)} {tmp} = {code};")
                for i, name in enumerate(stmt.names):
                    c_name = self.fresh(name)
                    lines.append(f"{self.c_type(typ[1][i])} {c_name} = {tmp}._{i};")
                    self.declare(name, Var(c_name, typ[1][i], stmt.mut), stmt)
                return
            declared = self.resolve_type(stmt.type, stmt) if stmt.type else None
            self.check_refinement(self.alias_of(stmt.type), stmt.value)
            c_name = self.fresh(stmt.name if stmt.name != "_" else "tmp")
            if isinstance(stmt.value, ast.Try):
                if declared is None:
                    _, inner_type = self.gen_expr(stmt.value.expr)
                    if not is_enum(inner_type):
                        self.error("'?' needs an Option or Result value", stmt)
                    _, inner_args = self.instantiations.get(
                        inner_type[1], (None, ()))
                    declared = inner_args[0] if inner_args else "i64"
                lines.append(f"{self.c_type(declared)} {c_name};")
                self.declare(stmt.name, Var(c_name, declared, stmt.mut), stmt)
                self.gen_try_assign(c_name, declared, stmt.value, lines)
                return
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
                lines.append("return 0;" if getattr(self, "in_main", False) else "return;" if self.current_ret == "void" else f"return {self.zero_value(self.current_ret)};")
            elif self.current_ret == "void":
                code, _ = self.gen_expr(stmt.value)
                lines.append(f"(void)({code});")
                lines.append("return 0;" if getattr(self, "in_main", False) else "return;")
            else:
                self.gen_return_value(stmt.value, lines)
            return
        if isinstance(stmt, ast.While):
            cond, typ = self.gen_expr(stmt.cond)
            if typ != "bool":
                self.error("while condition must be bool", stmt.cond)
            lines.append(f"while ({cond}) {{")
            end, cont = self.push_loop(stmt.label)
            self.gen_block_into(stmt.body, lines)
            self.pop_loop(lines, end, cont)
            return
        if isinstance(stmt, ast.Loop):
            lines.append("while (true) {")
            end, cont = self.push_loop(stmt.label)
            self.gen_block_into(stmt.body, lines)
            self.pop_loop(lines, end, cont)
            return
        if isinstance(stmt, ast.For):
            self.gen_for(stmt, lines)
            return
        if isinstance(stmt, ast.Break):
            if not self.loop_depth:
                self.error("break outside of a loop", stmt)
            if stmt.label:
                for label, end, cont in reversed(self.loop_labels):
                    if label == stmt.label:
                        lines.append(f"goto {end};")
                        return
                self.error(f"unknown loop label '{stmt.label}'", stmt)
            lines.append("break;")
            return
        if isinstance(stmt, ast.Continue):
            if not self.loop_depth:
                self.error("continue outside of a loop", stmt)
            if stmt.label:
                for label, end, cont in reversed(self.loop_labels):
                    if label == stmt.label:
                        lines.append(f"goto {cont};")
                        return
                self.error(f"unknown loop label '{stmt.label}'", stmt)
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
            if stmt.names:
                self.error("destructuring needs an array of tuples", stmt)
            start, st = self.gen_expr(iterable.start)
            endv, et = self.gen_expr(iterable.end)
            if not (is_int(st) and is_int(et)):
                self.error("range bounds must be integers", stmt)
            var_type = self.promote(st, et)
            c_name = self.fresh(stmt.var if stmt.var != "_" else "i")
            cmp_op = "<=" if iterable.inclusive else "<"
            if stmt.label:
                # Manual while so `continue 'label` still increments.
                end_tmp = self.fresh("range_end")
                lines.append(f"{self.c_type(var_type)} {c_name} = {start};")
                lines.append(f"{self.c_type(var_type)} {end_tmp} = {endv};")
                lines.append(f"while ({c_name} {cmp_op} {end_tmp}) {{")
                self.scopes.append({})
                if stmt.var != "_":
                    self.declare(stmt.var, Var(c_name, var_type, False), stmt)
                end, cont = self.push_loop(stmt.label)
                self.gen_block_into(stmt.body, lines)
                if cont:
                    lines.append(f"{cont}: ;")
                lines.append(f"{c_name}++;")
                self.loop_depth -= 1
                self.loop_labels.pop()
                self.scopes.pop()
                lines.append("}")
                if end:
                    lines.append(f"{end}: ;")
                return
            lines.append(f"for ({self.c_type(var_type)} {c_name} = {start}; "
                         f"{c_name} {cmp_op} {endv}; {c_name}++) {{")
            self.scopes.append({})
            if stmt.var != "_":
                self.declare(stmt.var, Var(c_name, var_type, False), stmt)
            end, cont = self.push_loop(stmt.label)
            self.gen_block_into(stmt.body, lines)
            self.scopes.pop()
            self.pop_loop(lines, end, cont)
            return
        code, typ = self.gen_expr(iterable)
        if not is_array(typ):
            self.error("for loop needs a range or an array", stmt)
        arr = self.fresh("arr")
        idx = self.fresh("idx")
        c_name = self.fresh(stmt.var if stmt.var and stmt.var != "_" else "item")
        lines.append(f"{self.c_type(typ)} {arr} = {code};")
        if stmt.label:
            lines.append(f"int64_t {idx} = 0;")
            lines.append(f"while ({idx} < {arr}.len) {{")
        else:
            lines.append(f"for (int64_t {idx} = 0; {idx} < {arr}.len; {idx}++) {{")
        lines.append(f"{self.c_type(typ[1])} {c_name} = {arr}.data[{idx}];")
        self.scopes.append({})
        if stmt.names:
            if not is_tuple(typ[1]) or len(typ[1][1]) != len(stmt.names):
                self.error("destructuring needs an array of tuples with "
                           f"{len(stmt.names)} element(s)", stmt)
            for i, name in enumerate(stmt.names):
                dn = self.fresh(name)
                lines.append(f"{self.c_type(typ[1][1][i])} {dn} = {c_name}._{i};")
                if name != "_":
                    self.declare(name, Var(dn, typ[1][1][i], False), stmt)
        elif stmt.var != "_":
            self.declare(stmt.var, Var(c_name, typ[1], False), stmt)
        end, cont = self.push_loop(stmt.label)
        self.gen_block_into(stmt.body, lines)
        if stmt.label:
            if cont:
                lines.append(f"{cont}: ;")
            lines.append(f"{idx}++;")
            self.loop_depth -= 1
            self.loop_labels.pop()
            self.scopes.pop()
            lines.append("}")
            if end:
                lines.append(f"{end}: ;")
        else:
            self.scopes.pop()
            self.pop_loop(lines, end, cont)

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

    def gen_try_assign(self, lhs, target_type, expr, lines):
        code, typ = self.gen_expr(expr.expr)
        if not is_enum(typ):
            self.error("'?' needs an Option or Result value", expr)
        base, args = self.instantiations.get(typ[1], (typ[1], ()))
        if base not in ("Option", "Result"):
            self.error("'?' needs an Option or Result value", expr)
        ok_variant = "Some" if base == "Option" else "Ok"
        err_variant = "None" if base == "Option" else "Err"
        tmp = self.fresh("try")
        lines.append(f"{self.c_type(typ)} {tmp} = {code};")
        lines.append(f"if ({tmp}.tag != BLOOD_{typ[1]}_{ok_variant}) {{")
        if self.current_ret == "void":
            lines.append("return;")
        else:
            ret_base, ret_args = self.instantiations.get(
                self.current_ret[1], (None, ())) if is_enum(self.current_ret) \
                else (None, ())
            if ret_base != base:
                self.error("'?' can only be used in a function returning "
                           f"{base}", expr)
            if base == "Option":
                lines.append(
                    f"return (Blood_{self.current_ret[1]})"
                    f"{{.tag = BLOOD_{self.current_ret[1]}_None}};")
            else:
                lines.append(
                    f"return (Blood_{self.current_ret[1]})"
                    f"{{.tag = BLOOD_{self.current_ret[1]}_Err, "
                    f".data.Err = {tmp}.data.Err}};")
        lines.append("}")
        payload_type = args[0] if args else target_type
        self.check_assignable(target_type, payload_type, expr)
        lines.append(f"{lhs} = {tmp}.data.{ok_variant};")

    def gen_assign_from(self, lhs, target_type, expr, lines):
        if isinstance(expr, ast.Try):
            self.gen_try_assign(lhs, target_type, expr, lines)
            return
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
        done = self.fresh("matched")
        lines.append(f"{self.c_type(typ)} {tmp} = {code};")
        lines.append(f"bool {done} = false;")
        for arm in expr.arms:
            cond, bindings = self.pattern_cond(arm.pattern, tmp, typ, expr)
            guard_cond = f"!{done}" if cond is None else f"!{done} && ({cond})"
            lines.append(f"if ({guard_cond}) {{")
            self.scopes.append({})
            for bind_name, bind_type, bind_code in bindings:
                c_name = self.fresh(bind_name)
                lines.append(f"{self.c_type(bind_type)} {c_name} = {bind_code};")
                self.declare(bind_name, Var(c_name, bind_type, False), arm)
            if arm.guard is not None:
                gcode, gtyp = self.gen_expr(arm.guard)
                if gtyp != "bool":
                    self.error("match guard must be bool", arm.guard)
                lines.append(f"if ({gcode}) {{")
            lines.append(f"{done} = true;")
            if isinstance(arm.body, ast.Block):
                if target is not None:
                    self.gen_block_assign(target, target_type, arm.body, lines)
                else:
                    self.gen_block_into(arm.body, lines)
            elif isinstance(arm.body, (ast.Assert, ast.Return, ast.Break,
                                       ast.Continue)):
                self.gen_stmt(arm.body, lines)
            elif target is not None:
                self.gen_assign_from(target, target_type, arm.body, lines)
            elif isinstance(arm.body, (ast.If, ast.Match)):
                self.gen_branch_stmt(arm.body, lines)
            else:
                arm_code, _ = self.gen_expr(arm.body)
                lines.append(f"(void)({arm_code});")
            if arm.guard is not None:
                lines.append("}")
            self.scopes.pop()
            lines.append("}")
        lines.append(f"(void){done};")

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
        if pattern.kind == "range":
            lo, hi, inclusive = pattern.value
            op = "<=" if inclusive else "<"
            return f"{tmp} >= {lo} && {tmp} {op} {hi}", []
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
            self.error(f"undefined name '{expr.name}'" + self.suggest(expr.name, self.visible_names()), expr)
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
            if isinstance(expr.func, ast.FieldAccess) and \
                    self.dotted_name(expr.func) == "Map.new" and is_map(expected):
                ks = self.type_suffix(expected[1])
                vs = self.type_suffix(expected[2])
                return f"blood_map_new_{ks}_{vs}()", expected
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
            expr._expected = expected
            return self.gen_struct_lit(expr)
        if isinstance(expr, ast.VariantLit):
            return self.gen_variant_lit(expr, expected)
        if isinstance(expr, ast.TupleLit):
            codes = []
            types = []
            expected_items = expected[1] if is_tuple(expected) else [None] * len(expr.items)
            for item, exp in zip(expr.items, expected_items):
                code, typ = self.gen_expr(item, expected=exp)
                codes.append(code)
                types.append(typ)
            result = ("tuple", tuple(types))
            self.tuple_types.add(result)
            fields = ", ".join(f"._{i} = {c}" for i, c in enumerate(codes))
            return f"({self.c_type(result)}){{{fields}}}", result
        if isinstance(expr, ast.Closure):
            return self.gen_closure(expr, expected)
        if isinstance(expr, ast.Try):
            self.error("'?' is only supported in let, assignment and return "
                       "positions", expr)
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
            return self.c_string(expr.value), "str"
        if expr.kind == "bool":
            return ("true" if expr.value else "false"), "bool"
        if expr.kind == "void":
            return "0", "void"
        self.error("unsupported literal", expr)

    def c_string(self, value):
        out = ['"']
        for ch in value:
            if ch == '"':
                out.append('\\"')
            elif ch == "\\":
                out.append("\\\\")
            elif ch == "\n":
                out.append("\\n")
            elif ch == "\t":
                out.append("\\t")
            elif ch == "\r":
                out.append("\\r")
            elif ord(ch) < 32:
                out.append(f"\\x{ord(ch):02x}")
            else:
                out.append(ch)
        out.append('"')
        return "".join(out)

    def gen_binop(self, expr):
        if expr.op in ("&&", "||"):
            left, lt = self.gen_expr(expr.left)
            right, rt = self.gen_expr(expr.right)
            if lt != "bool" or rt != "bool":
                self.error(f"'{expr.op}' needs bool operands", expr)
            return f"({left} {expr.op} {right})", "bool"
        folded = self.const_eval(expr)
        if folded is not None and expr.op not in ("&&", "||"):
            if isinstance(folded, bool):
                return ("true" if folded else "false"), "bool"
            if isinstance(folded, float):
                return repr(folded), "f64"
            return f"{int(folded)}LL", "i64"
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
        if expr.name in self.generic_structs:
            template = self.generic_structs[expr.name]
            if is_struct(expected_type := getattr(expr, "_expected", None)) and \
                    self.instantiations.get(expected_type[1], (None,))[0] == expr.name:
                decl = self.structs[expected_type[1]]
                return self.gen_struct_lit_typed(expr, decl, expected_type[1])
            subst = {}
            given = dict(expr.fields)
            for fname, tref in template.fields:
                if fname in given:
                    _, typ = self.gen_expr(given[fname])
                    self.unify(tref, typ, template.type_params, subst, expr)
            missing = [tp for tp in template.type_params if tp not in subst]
            if missing:
                self.error(f"cannot infer type parameter(s) {missing} for "
                           f"{expr.name}; add a type annotation", expr)
            args = tuple(subst[tp] for tp in template.type_params)
            result = self.instantiate_struct(expr.name, args, expr)
            return self.gen_struct_lit_typed(expr, self.structs[result[1]], result[1])
        if expr.name not in self.structs:
            self.error(f"unknown struct '{expr.name}'", expr)
        decl = self.structs[expr.name]
        return self.gen_struct_lit_typed(expr, decl, expr.name)

    def gen_struct_lit_typed(self, expr, decl, type_name_):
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
        return f"(Blood_{type_name_}){{{', '.join(parts)}}}", ("struct", type_name_)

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
                    generic_matches = [
                        name for name, decl in self.generic_enums.items()
                        if any(v == expr.variant for v, _ in decl.variants)]
                    if len(generic_matches) == 1 and expr.arg is not None:
                        gname = generic_matches[0]
                        template = self.generic_enums[gname]
                        subst = {}
                        for vname, tref in template.variants:
                            if vname == expr.variant and tref is not None:
                                _, typ = self.gen_expr(expr.arg)
                                self.unify(tref, typ, template.type_params,
                                           subst, expr)
                        if all(tp in subst for tp in template.type_params):
                            args = tuple(subst[tp] for tp in template.type_params)
                            result = self.instantiate_enum(gname, args, expr)
                            enum_name = result[1]
                        else:
                            self.error(f"cannot infer type parameters for "
                                       f"'.{expr.variant}'; add a type annotation",
                                       expr)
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
        if is_tuple(obj_type):
            if expr.name.isdigit() and int(expr.name) < len(obj_type[1]):
                idx = int(expr.name)
                return f"{obj_code}._{idx}", obj_type[1][idx]
            self.error(f"tuple has no element '{expr.name}'", expr)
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

    def free_variables(self, node):
        import dataclasses
        used = []
        declared = set()
        def walk(n):
            if isinstance(n, ast.Ident):
                if n.name not in used:
                    used.append(n.name)
                return
            if isinstance(n, ast.Let):
                declared.add(n.name)
            if isinstance(n, ast.Param):
                declared.add(n.name)
            if isinstance(n, ast.For):
                declared.add(n.var)
            if isinstance(n, ast.Pattern) and n.kind == "bind":
                declared.add(n.value)
            if dataclasses.is_dataclass(n):
                for f in dataclasses.fields(n):
                    walk(getattr(n, f.name))
            elif isinstance(n, (list, tuple)):
                for item in n:
                    walk(item)
        walk(node)
        return [name for name in used if name not in declared]

    def gen_closure(self, expr, expected):
        expected_params = expected[1] if is_fn(expected) or is_closure(expected) else []
        param_types = []
        for i, param in enumerate(expr.params):
            if param.type is not None:
                param_types.append(self.resolve_type(param.type, param))
            elif i < len(expected_params):
                param_types.append(expected_params[i])
            else:
                self.error("closure parameter needs a type annotation", param)
        ret = self.resolve_type(expr.ret, expr) if expr.ret else \
            (expected[2] if is_fn(expected) or is_closure(expected) else None)
        captures = []
        for name in self.free_variables(expr.body):
            var = self.lookup(name)
            if var is not None:
                captures.append((name, var))
        if captures and is_fn(expected):
            self.error("a capturing closure cannot be used as a plain fn; "
                       "remove the fn type annotation", expr)
        saved_scopes, saved_ret = self.scopes, self.current_ret
        saved_loop = self.loop_depth
        self.scopes = [{}]
        name = self.fresh("closure")
        env_name = f"BloodEnv_{name}"
        for cap_name, var in captures:
            if var.mut:
                self.declare(cap_name, Var(f"env->{cap_name}", var.type,
                                           True, is_ptr=True), expr)
            else:
                self.declare(cap_name, Var(f"env->{cap_name}", var.type,
                                           False), expr)
        for param, ptype in zip(expr.params, param_types):
            self.declare(param.name, Var(f"blood_p_{param.name}", ptype, False), param)
        lines = []
        if isinstance(expr.body, ast.Block):
            if ret is None:
                self.current_ret = "void"
                self.gen_block_into(expr.body, lines)
            else:
                self.current_ret = ret
                self.gen_block_into(expr.body, lines, tail_as_return=True)
        else:
            code, typ = self.gen_expr(expr.body, expected=ret)
            if ret is None:
                ret = typ
            lines.append(f"return {self.cast(code, typ, ret)};")
        self.scopes, self.current_ret, self.loop_depth = saved_scopes, saved_ret, saved_loop
        ret = ret or "void"
        closure_type = ("closure", tuple(param_types), ret)
        self.closure_types.add(closure_type)
        env_fields = []
        for cap_name, var in captures:
            if var.mut:
                env_fields.append(f"{self.c_type(var.type)}* {cap_name};")
            else:
                env_fields.append(f"{self.c_type(var.type)} {cap_name};")
        if not env_fields:
            env_fields.append("int _unused;")
        self.extra_bodies.append(
            f"typedef struct {{ {' '.join(env_fields)} }} {env_name};")
        params = ", ".join(
            ["void* env_raw"] +
            [f"{self.c_type(t)} blood_p_{param.name}"
             for param, t in zip(expr.params, param_types)])
        indented = "\n".join("    " + line if line else line
                             for line in "\n".join(lines).split("\n"))
        self.extra_bodies.append(
            f"static {self.c_type(ret)} {name}({params}) {{\n"
            f"    {env_name}* env = ({env_name}*)env_raw; (void)env;\n"
            f"{indented}\n}}")
        if is_fn(expected):
            plain = self.fresh("fn")
            plain_params = ", ".join(
                f"{self.c_type(t)} blood_p_{param.name}"
                for param, t in zip(expr.params, param_types)) or "void"
            call_args = ", ".join(
                ["NULL"] + [f"blood_p_{param.name}" for param in expr.params])
            self.extra_bodies.append(
                f"static {self.c_type(ret)} {plain}({plain_params}) "
                f"{{ return {name}({call_args}); }}")
            fn_type = ("fn", tuple(param_types), ret)
            self.fn_types.add(fn_type)
            return plain, fn_type
        if captures:
            maker = self.fresh("make_closure")
            maker_params = []
            assignments = []
            for cap_name, var in captures:
                if var.mut:
                    maker_params.append(f"{self.c_type(var.type)}* {cap_name}")
                else:
                    maker_params.append(f"{self.c_type(var.type)} {cap_name}")
                assignments.append(f"env->{cap_name} = {cap_name};")
            self.extra_bodies.append(
                f"static {self.c_type(closure_type)} {maker}"
                f"({', '.join(maker_params)}) {{\n"
                f"    {env_name}* env = ({env_name}*)malloc(sizeof({env_name}));\n"
                + "\n".join("    " + a for a in assignments) + "\n"
                f"    {self.c_type(closure_type)} out; out.fn = {name}; "
                f"out.env = env; return out;\n}}")
            call_args = []
            for cap_name, var in captures:
                if var.mut:
                    call_args.append(var.c_name if var.is_ptr else f"&{var.c_name}")
                else:
                    call_args.append(f"(*{var.c_name})" if var.is_ptr else var.c_name)
            return f"{maker}({', '.join(call_args)})", closure_type
        return (f"({self.c_type(closure_type)}){{.fn = {name}, .env = NULL}}",
                closure_type)

    def instantiate_generic_fn(self, name, arg_types, node):
        template = self.generic_fns[name]
        subst = {}
        closure_params = {}
        for param, actual in zip(template.params, arg_types):
            self.unify(param.type, actual, template.type_params, subst, node)
            if param.type is not None and param.type.name == "fn" and is_closure(actual):
                closure_params[param.name] = actual
        missing = [tp for tp in template.type_params if tp not in subst]
        if missing:
            self.error(f"cannot infer type parameter(s) {missing} for {name}",
                       node)
        args = tuple(subst[tp] for tp in template.type_params)
        mangled = name + "_" + "_".join(self.type_suffix(a) for a in args)
        if mangled not in self.functions:
            decl = ast.FnDecl(name=mangled, params=template.params,
                              ret=template.ret, body=template.body)
            decl.resolved_params = [
                (param.name, self.substitute(param.type, subst, node), param.mut)
                for param in template.params]
            for i, (pname, ptype, pmut) in enumerate(decl.resolved_params):
                if pname in closure_params:
                    decl.resolved_params[i] = (pname, closure_params[pname], pmut)
            decl.resolved_ret = self.substitute(template.ret, subst, node) \
                if template.ret else "void"
            self.functions[mangled] = decl
            self.pending_bodies.append(decl)
        return self.functions[mangled]

    def call_function(self, decl, expr):
        if len(expr.args) != len(decl.resolved_params):
            self.error(f"{decl.name} takes {len(decl.resolved_params)} "
                       f"argument(s), got {len(expr.args)}", expr)
        codes = []
        for arg, mut_arg, param, (pname, ptype, pmut) in zip(
                expr.args, expr.mut_args, decl.params, decl.resolved_params):
            self.check_refinement(self.alias_of(param.type), arg)
            if pmut and (is_struct(ptype) or is_enum(ptype) or is_array(ptype)):
                if not mut_arg:
                    self.error(f"parameter '{pname}' of {decl.name} is mut; "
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
        return f"blood_fn_{decl.name}({', '.join(codes)})", decl.resolved_ret

    def gen_method_call(self, expr, expected):
        func = expr.func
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
            if is_array(typ) or is_map(typ):
                return f"{code}.len", "i64"
            self.error(f"len() is not available on {type_name(typ)}", expr)
        dotted = self.dotted_name(func)
        if dotted == "Map.new":
            self.error("Map.new() needs a type annotation, e.g. "
                       "let m: Map<str, i64> = Map.new()", expr)
        if dotted in ("std.println", "std.print", "io.println", "io.print"):
            return self.gen_print(expr, newline=dotted.endswith("println"))
        obj_code, obj_type = self.gen_expr(func.obj)
        if is_enum(obj_type):
            base, args = self.instantiations.get(obj_type[1], (obj_type[1], ()))
            if base in ("Option", "Result"):
                return self.gen_option_result_method(expr, obj_code, obj_type,
                                                     base, args, method)
        if is_map(obj_type):
            return self.gen_map_method(expr, obj_code, obj_type, method)
        if obj_type == "str":
            return self.gen_str_method(expr, obj_code, method)
        if is_array(obj_type):
            return self.gen_array_method(expr, obj_code, obj_type, method)
        base_name = None
        subst = {}
        if is_struct(obj_type) or is_enum(obj_type):
            base_name, args = self.instantiations.get(
                obj_type[1], (obj_type[1], ()))
            template = self.generic_structs.get(base_name) or \
                self.generic_enums.get(base_name)
            if template is not None:
                subst = dict(zip(template.type_params, args))
        if base_name is not None and base_name in self.impls:
            for method_decl in self.impls[base_name]:
                if method_decl.name == method:
                    return self.call_method(method_decl, expr, obj_code,
                                            obj_type, subst)
        self.error(f"unsupported method call '.{method}()' on "
                   f"{type_name(obj_type)}", expr)

    def call_method(self, method_decl, expr, obj_code, obj_type, subst):
        self_param = method_decl.params[0] if method_decl.params else None
        if self_param is None or self_param.name != "self":
            self.error(f"method {method_decl.name} must take 'self' first", expr)
        rest_params = method_decl.params[1:]
        if len(expr.args) != len(rest_params):
            self.error(f"{method_decl.name} takes {len(rest_params)} "
                       f"argument(s), got {len(expr.args)}", expr)
        arg_values = []
        for arg, param in zip(expr.args, rest_params):
            expected = None
            if not method_decl.type_params:
                expected = self.substitute(param.type, subst, expr)
            code, typ = self.gen_expr(arg, expected=expected)
            arg_values.append((arg, code, typ))
            if method_decl.type_params:
                self.unify(param.type, typ, method_decl.type_params, subst, expr)
        missing = [tp for tp in method_decl.type_params if tp not in subst]
        if missing:
            self.error(f"cannot infer type parameter(s) {missing} for "
                       f"{method_decl.name}", expr)
        suffix = self.type_suffix(obj_type)
        if method_decl.type_params:
            suffix += "_" + "_".join(
                self.type_suffix(subst[tp]) for tp in method_decl.type_params)
        mangled = f"{method_decl.name}_{suffix}"
        if mangled not in self.functions:
            decl = ast.FnDecl(name=mangled, params=method_decl.params,
                              ret=method_decl.ret, body=method_decl.body)
            resolved = []
            for param in method_decl.params:
                if param.name == "self":
                    resolved.append(("self", obj_type, param.mut))
                else:
                    resolved.append((param.name,
                                     self.substitute(param.type, subst, expr),
                                     param.mut))
            for i, param in enumerate(method_decl.params):
                if param.type is not None and param.type.name == "fn":
                    arg_index = i - 1
                    if 0 <= arg_index < len(arg_values) and \
                            is_closure(arg_values[arg_index][2]):
                        resolved[i] = (resolved[i][0],
                                       arg_values[arg_index][2], resolved[i][2])
            decl.resolved_params = resolved
            decl.resolved_ret = self.substitute(method_decl.ret, subst, expr) \
                if method_decl.ret else "void"
            self.functions[mangled] = decl
            self.pending_bodies.append(decl)
        decl = self.functions[mangled]
        codes = []
        if self_param.mut and (is_struct(obj_type) or is_enum(obj_type)
                               or is_array(obj_type)):
            obj = expr.func.obj
            if not isinstance(obj, ast.Ident):
                self.error("a mut method needs a variable receiver", expr)
            var = self.lookup(obj.name)
            if var is None or not var.mut:
                self.error(f"'{obj.name}' must be declared 'let mut' to call "
                           f"mut method {method_decl.name}", expr)
            codes.append(var.c_name if var.is_ptr else f"&{var.c_name}")
        else:
            codes.append(obj_code)
        for (arg, code, typ), (_, ptype, _) in zip(
                arg_values, decl.resolved_params[1:]):
            self.check_assignable(ptype, typ, arg)
            codes.append(self.cast(code, typ, ptype))
        return f"blood_fn_{mangled}({', '.join(codes)})", decl.resolved_ret

    def gen_option_result_method(self, expr, obj_code, obj_type, base, args, method):
        ok = "Some" if base == "Option" else "Ok"
        inner = args[0] if args else "i64"
        tag = f"{obj_code}.tag == BLOOD_{obj_type[1]}_{ok}"
        if method in ("is_some", "is_ok") and not expr.args:
            return tag, "bool"
        if method in ("is_none", "is_err") and not expr.args:
            return f"!({tag})", "bool"
        if method == "unwrap_or" and len(expr.args) == 1:
            code, typ = self.gen_expr(expr.args[0], expected=inner)
            self.check_assignable(inner, typ, expr.args[0])
            return (f"({tag} ? {obj_code}.data.{ok} : "
                    f"{self.cast(code, typ, inner)})", inner)
        if method in ("unwrap", "expect"):
            msg = "called unwrap on None/Err"
            if method == "expect" and len(expr.args) == 1:
                mcode, _ = self.gen_expr(expr.args[0], expected="str")
                msg_expr = mcode
            elif not expr.args:
                msg_expr = f'"{msg}"'
            else:
                self.error(f".{method}() takes {'one' if method=='expect' else 'no'} argument(s)", expr)
            return (f"({tag} ? {obj_code}.data.{ok} : "
                    f"(fprintf(stderr, \"panic: %s\\n\", {msg_expr}), "
                    f"exit(1), {self.zero_value(inner)}))", inner)
        if method == "map" and len(expr.args) == 1:
            code, typ = self.gen_expr(expr.args[0])
            if not (is_fn(typ) or is_closure(typ)) or len(typ[1]) != 1:
                self.error("map() needs a one-argument function", expr)
            self.check_assignable(inner, typ[1][0], expr.args[0])
            ret = typ[2]
            if base == "Option":
                new_type = self.instantiate_enum("Option", (ret,), expr)
            else:
                new_type = self.instantiate_enum("Result", (ret, args[1]), expr)
            call = (f"{code}.fn({code}.env, {obj_code}.data.{ok})"
                    if is_closure(typ) else f"{code}({obj_code}.data.{ok})")
            err_part = (f"(Blood_{new_type[1]}){{.tag = BLOOD_{new_type[1]}_None}}"
                        if base == "Option" else
                        f"(Blood_{new_type[1]}){{.tag = BLOOD_{new_type[1]}_Err, "
                        f".data.Err = {obj_code}.data.Err}}")
            return (f"({tag} ? (Blood_{new_type[1]}){{.tag = "
                    f"BLOOD_{new_type[1]}_{ok}, .data.{ok} = {call}}} : "
                    f"{err_part})", new_type)
        if method == "and_then" and len(expr.args) == 1:
            code, typ = self.gen_expr(expr.args[0])
            if not (is_fn(typ) or is_closure(typ)) or len(typ[1]) != 1:
                self.error("and_then() needs a one-argument function", expr)
            ret = typ[2]
            if not is_enum(ret):
                self.error("and_then() function must return Option/Result", expr)
            rbase, _ = self.instantiations.get(ret[1], (ret[1], ()))
            if rbase != base:
                self.error(f"and_then() must return {base}", expr)
            call = (f"{code}.fn({code}.env, {obj_code}.data.{ok})"
                    if is_closure(typ) else f"{code}({obj_code}.data.{ok})")
            err_part = (f"(Blood_{ret[1]}){{.tag = BLOOD_{ret[1]}_None}}"
                        if base == "Option" else
                        f"(Blood_{ret[1]}){{.tag = BLOOD_{ret[1]}_Err, "
                        f".data.Err = {obj_code}.data.Err}}")
            return f"({tag} ? {call} : {err_part})", ret
        self.error(f"unsupported {base} method '.{method}()'", expr)

    def gen_map_method(self, expr, obj_code, obj_type, method):
        key_t, val_t = obj_type[1], obj_type[2]
        name = f"{self.type_suffix(key_t)}_{self.type_suffix(val_t)}"
        receiver = expr.func.obj
        def mut_receiver():
            if not isinstance(receiver, ast.Ident):
                self.error(f".{method}() needs a variable receiver", expr)
            var = self.lookup(receiver.name)
            if var is None or not var.mut:
                self.error(f"'{receiver.name}' must be declared 'let mut' "
                           f"for .{method}()", expr)
            return var.c_name if var.is_ptr else f"&{var.c_name}"
        def arg(index, expected):
            code, typ = self.gen_expr(expr.args[index], expected=expected)
            self.check_assignable(expected, typ, expr.args[index])
            return self.cast(code, typ, expected)
        if method == "set" and len(expr.args) == 2:
            return (f"blood_map_set_{name}({mut_receiver()}, "
                    f"{arg(0, key_t)}, {arg(1, val_t)})", "void")
        if method == "get_or" and len(expr.args) == 2:
            return (f"blood_map_get_or_{name}({mut_receiver()}, "
                    f"{arg(0, key_t)}, {arg(1, val_t)})", val_t)
        if method == "has" and len(expr.args) == 1:
            return f"blood_map_has_{name}({mut_receiver()}, {arg(0, key_t)})", "bool"
        if method == "remove" and len(expr.args) == 1:
            return (f"blood_map_remove_{name}({mut_receiver()}, "
                    f"{arg(0, key_t)})", "bool")
        if method == "keys" and not expr.args:
            self.array_elems.add(key_t)
            return f"blood_map_keys_{name}({mut_receiver()})", ("array", key_t)
        if method == "values" and not expr.args:
            self.array_elems.add(val_t)
            return f"blood_map_values_{name}({mut_receiver()})", ("array", val_t)
        if method == "len" and not expr.args:
            return f"{obj_code}.len", "i64"
        self.error(f"unsupported Map method '.{method}()'", expr)

    def gen_str_method(self, expr, obj_code, method):
        def arg_str(index=0):
            code, typ = self.gen_expr(expr.args[index], expected="str")
            self.check_assignable("str", typ, expr.args[index])
            return code
        simple = {
            "upper": f"blood_str_upper({obj_code})",
            "lower": f"blood_str_lower({obj_code})",
            "trim": f"blood_str_trim({obj_code})",
        }
        if method in simple and not expr.args:
            return simple[method], "str"
        if method == "contains" and len(expr.args) == 1:
            return f"(strstr({obj_code}, {arg_str()}) != NULL)", "bool"
        if method == "starts_with" and len(expr.args) == 1:
            return f"blood_str_starts_with({obj_code}, {arg_str()})", "bool"
        if method == "ends_with" and len(expr.args) == 1:
            return f"blood_str_ends_with({obj_code}, {arg_str()})", "bool"
        if method == "split" and len(expr.args) == 1:
            self.array_elems.add("str")
            return f"blood_str_split({obj_code}, {arg_str()})", ("array", "str")
        if method == "replace" and len(expr.args) == 2:
            return f"blood_str_replace({obj_code}, {arg_str(0)}, {arg_str(1)})", "str"
        if method == "split_whitespace" and not expr.args:
            self.array_elems.add("str")
            return f"blood_str_split_whitespace({obj_code})", ("array", "str")
        if method == "parse_i64" and not expr.args:
            return f"strtoll({obj_code}, NULL, 10)", "i64"
        if method == "parse_f64" and not expr.args:
            return f"strtod({obj_code}, NULL)", "f64"
        if method == "repeat" and len(expr.args) == 1:
            code, typ = self.gen_expr(expr.args[0], expected="i64")
            return f"blood_str_repeat({obj_code}, {code})", "str"
        if method in ("pad_left", "pad_right") and len(expr.args) in (1, 2):
            wcode, _ = self.gen_expr(expr.args[0], expected="i64")
            pad = arg_str(1) if len(expr.args) == 2 else '" "'
            left = "true" if method == "pad_left" else "false"
            return f"blood_str_pad({obj_code}, {wcode}, {pad}, {left})", "str"
        if method == "lines" and not expr.args:
            self.array_elems.add("str")
            return f'blood_str_split({obj_code}, "\\n")', ("array", "str")
        if method == "index_of" and len(expr.args) == 1:
            return f"blood_str_index_of({obj_code}, {arg_str()})", "i64"
        if method == "is_empty" and not expr.args:
            return f"({obj_code}[0] == '\\0')", "bool"
        self.error(f"unsupported string method '.{method}()'", expr)

    def gen_array_method(self, expr, obj_code, obj_type, method):
        elem = obj_type[1]
        suffix = self.type_suffix(elem)
        self.array_elems.add(elem)
        receiver = expr.func.obj
        def mut_receiver():
            if not isinstance(receiver, ast.Ident):
                self.error(f".{method}() needs a variable receiver", expr)
            var = self.lookup(receiver.name)
            if var is None or not var.mut:
                self.error(f"'{receiver.name}' must be declared 'let mut' "
                           f"for .{method}()", expr)
            return var.c_name if var.is_ptr else f"&{var.c_name}"
        if method == "push" and len(expr.args) == 1:
            code, typ = self.gen_expr(expr.args[0], expected=elem)
            self.check_assignable(elem, typ, expr.args[0])
            return f"blood_push_{suffix}({mut_receiver()}, {code})", "void"
        if method == "pop" and not expr.args:
            return f"blood_pop_{suffix}({mut_receiver()})", elem
        if method == "contains" and len(expr.args) == 1:
            code, typ = self.gen_expr(expr.args[0], expected=elem)
            self.check_assignable(elem, typ, expr.args[0])
            return f"blood_contains_{suffix}({obj_code}, {code})", "bool"
        if method == "reverse" and not expr.args:
            return f"blood_reverse_{suffix}({mut_receiver()})", "void"
        if method == "sort" and not expr.args:
            if not (is_num(elem) or elem == "str"):
                self.error("sort() needs numeric or string elements", expr)
            return f"blood_sort_{suffix}({mut_receiver()})", "void"
        if method == "map" and len(expr.args) == 1:
            code, typ = self.gen_expr(expr.args[0])
            if not (is_fn(typ) or is_closure(typ)) or len(typ[1]) != 1:
                self.error("map() needs a one-argument function", expr)
            self.check_assignable(elem, typ[1][0], expr.args[0])
            self.array_elems.add(typ[2])
            if is_closure(typ):
                self.map_env_uses.add((elem, typ[2]))
                return (f"blood_map_env_{suffix}_{self.type_suffix(typ[2])}"
                        f"({obj_code}, {code})", ("array", typ[2]))
            self.map_uses.add((elem, typ[2]))
            return (f"blood_map_{suffix}_{self.type_suffix(typ[2])}"
                    f"({obj_code}, {code})", ("array", typ[2]))
        if method == "filter" and len(expr.args) == 1:
            code, typ = self.gen_expr(expr.args[0])
            if not (is_fn(typ) or is_closure(typ)) or typ[2] != "bool":
                self.error("filter() needs a function returning bool", expr)
            if is_closure(typ):
                self.filter_env_uses.add(elem)
                return f"blood_filter_env_{suffix}({obj_code}, {code})", obj_type
            self.filter_uses.add(elem)
            return f"blood_filter_{suffix}({obj_code}, {code})", obj_type
        if method in ("any", "all", "count") and len(expr.args) == 1:
            code, typ = self.gen_expr(expr.args[0])
            if not (is_fn(typ) or is_closure(typ)) or typ[2] != "bool":
                self.error(f"{method}() needs a function returning bool", expr)
            result_type = "i64" if method == "count" else "bool"
            if is_closure(typ):
                self.pred_env_uses.add(elem)
                return f"blood_{method}_env_{suffix}({obj_code}, {code})", result_type
            self.pred_uses.add(elem)
            return f"blood_{method}_{suffix}({obj_code}, {code})", result_type
        if method == "sum" and not expr.args:
            if not is_num(elem):
                self.error("sum() needs numeric elements", expr)
            self.sum_uses.add(elem)
            return f"blood_sum_{suffix}({obj_code})", elem
        if method == "fold" and len(expr.args) == 2:
            init_code, acc_type = self.gen_expr(expr.args[0])
            code, typ = self.gen_expr(expr.args[1])
            if not (is_fn(typ) or is_closure(typ)) or len(typ[1]) != 2:
                self.error("fold() needs a two-argument function", expr)
            if is_closure(typ):
                self.fold_env_uses.add((elem, acc_type))
                return (f"blood_fold_env_{suffix}_{self.type_suffix(acc_type)}"
                        f"({obj_code}, {init_code}, {code})", acc_type)
            self.fold_uses.add((elem, acc_type))
            return (f"blood_fold_{suffix}_{self.type_suffix(acc_type)}"
                    f"({obj_code}, {init_code}, {code})", acc_type)
        if method == "join" and len(expr.args) == 1 and elem == "str":
            sep, typ = self.gen_expr(expr.args[0], expected="str")
            return f"blood_str_join({obj_code}, {sep})", "str"
        if method == "first" and not expr.args:
            return (f"({obj_code}.len > 0 ? {obj_code}.data[0] : "
                    f"{self.zero_value(elem)})", elem)
        if method == "last" and not expr.args:
            return (f"({obj_code}.len > 0 ? {obj_code}.data[{obj_code}.len - 1] : "
                    f"{self.zero_value(elem)})", elem)
        if method == "is_empty" and not expr.args:
            return f"({obj_code}.len == 0)", "bool"
        if method in ("min", "max") and not expr.args:
            if not (is_num(elem) or elem == "str"):
                self.error(f"{method}() needs numeric or string elements", expr)
            self.minmax_uses.add(elem)
            return f"blood_{method}_{suffix}({obj_code})", elem
        if method in ("take", "drop") and len(expr.args) == 1:
            code, _ = self.gen_expr(expr.args[0], expected="i64")
            self.slice_uses.add(elem)
            return f"blood_{method}_{suffix}({obj_code}, {code})", obj_type
        if method == "reversed" and not expr.args:
            self.slice_uses.add(elem)
            return f"blood_reversed_{suffix}({obj_code})", obj_type
        self.error(f"unsupported array method '.{method}()'", expr)

    def gen_builtin(self, name, expr):
        def args_of(types):
            if len(expr.args) != len(types):
                self.error(f"{name} takes {len(types)} argument(s), "
                           f"got {len(expr.args)}", expr)
            codes = []
            for arg, expected in zip(expr.args, types):
                code, typ = self.gen_expr(arg, expected=expected)
                self.check_assignable(expected, typ, arg)
                codes.append(self.cast(code, typ, expected))
            return codes
        if name in ("sqrt", "floor", "ceil", "sin", "cos", "tan", "asin", "acos", "atan", "exp", "log"):
            return f"{name}({args_of(['f64'])[0]})", "f64"
        if name == "atan2":
            a, b = args_of(["f64", "f64"])
            return f"atan2({a}, {b})", "f64"
        if name == "pow":
            a, b = args_of(["f64", "f64"])
            return f"pow({a}, {b})", "f64"
        if name == "abs":
            code, typ = self.gen_expr(expr.args[0]) if expr.args else ("0", "i64")
            if typ in FLOAT_TYPES:
                return f"fabs({code})", "f64"
            return f"llabs({code})", "i64"
        if name in ("min", "max") and len(expr.args) == 2:
            a_code, a_type = self.gen_expr(expr.args[0])
            b_code, b_type = self.gen_expr(expr.args[1], expected=a_type)
            op = "<" if name == "min" else ">"
            return f"(({a_code}) {op} ({b_code}) ? ({a_code}) : ({b_code}))", a_type
        if name == "to_str" and len(expr.args) == 1:
            code, typ = self.gen_expr(expr.args[0])
            if typ == "str":
                return code, "str"
            if typ == "bool":
                return f"({code} ? \"true\" : \"false\")", "str"
            if typ in FLOAT_TYPES:
                return f"blood_to_str_f64({code})", "str"
            if is_num(typ):
                return f"blood_to_str_i64({code})", "str"
            self.error(f"to_str() is not available for {type_name(typ)}", expr)
        if name == "chr":
            return f"blood_chr({args_of(['i64'])[0]})", "str"
        if name == "read_file":
            return f"blood_read_file({args_of(['str'])[0]})", "str"
        if name == "write_file":
            a, b = args_of(["str", "str"])
            return f"blood_write_file({a}, {b})", "bool"
        if name == "input":
            if expr.args:
                code, _ = self.gen_expr(expr.args[0], expected="str")
                return f"(printf(\"%s\", {code}), blood_input_line())", "str"
            return "blood_input_line()", "str"
        if name == "args":
            self.array_elems.add("str")
            return "blood_args()", ("array", "str")
        if name == "env":
            code = args_of(["str"])[0]
            return f"(getenv({code}) ? getenv({code}) : \"\")", "str"
        if name == "exit":
            return f"exit((int)({args_of(['i64'])[0]}))", "void"
        if name == "panic":
            code = args_of(["str"])[0]
            return (f"(fprintf(stderr, \"panic: %s\\n\", {code}), exit(1), 0)",
                    "void")
        if name == "now_ms":
            return ("(int64_t)(clock() * 1000 / CLOCKS_PER_SEC)", "i64")
        if name == "base64_encode":
            return f"blood_b64_encode({args_of(['str'])[0]})", "str"
        if name == "base64_decode":
            return f"blood_b64_decode({args_of(['str'])[0]})", "str"
        if name == "json_escape":
            return f"blood_json_escape({args_of(['str'])[0]})", "str"
        if name == "hash_str":
            return f"(int64_t)blood_hash_str({args_of(['str'])[0]})", "i64"
        if name == "path_basename":
            return f"blood_path_basename({args_of(['str'])[0]})", "str"
        if name == "path_dirname":
            return f"blood_path_dirname({args_of(['str'])[0]})", "str"
        if name == "path_extension":
            return f"blood_path_extension({args_of(['str'])[0]})", "str"
        if name == "gcd":
            a, b = args_of(["i64", "i64"])
            return f"blood_gcd({a}, {b})", "i64"
        if name == "clamp" and len(expr.args) == 3:
            codes = [self.gen_expr(a) for a in expr.args]
            v, lo, hi = [c[0] for c in codes]
            return f"(({v}) < ({lo}) ? ({lo}) : (({v}) > ({hi}) ? ({hi}) : ({v})))", codes[0][1]
        if name == "sign" and len(expr.args) == 1:
            code, typ = self.gen_expr(expr.args[0])
            return f"(({code}) > 0 ? 1 : (({code}) < 0 ? -1 : 0))", "i64"
        if name == "random_i64":
            a, b = args_of(["i64", "i64"])
            return (f"({a} + (int64_t)(rand() % (int)(({b}) - ({a}) + 1)))",
                    "i64")
        return None

    def gen_call(self, expr, expected):
        func = expr.func
        if isinstance(func, ast.FieldAccess):
            return self.gen_method_call(expr, expected)
        if isinstance(func, ast.Ident):
            name = func.name
            if name in ("println", "print"):
                return self.gen_print(expr, newline=name == "println")
            var = self.lookup(name)
            if var is not None and is_closure(var.type):
                if len(expr.args) != len(var.type[1]):
                    self.error(f"{name} takes {len(var.type[1])} argument(s), "
                               f"got {len(expr.args)}", expr)
                codes = []
                for arg, ptype in zip(expr.args, var.type[1]):
                    code, typ = self.gen_expr(arg, expected=ptype)
                    self.check_assignable(ptype, typ, arg)
                    codes.append(self.cast(code, typ, ptype))
                return (f"{var.c_name}.fn({var.c_name}.env"
                        f"{', ' + ', '.join(codes) if codes else ''})",
                        var.type[2])
            if var is not None and is_fn(var.type):
                if len(expr.args) != len(var.type[1]):
                    self.error(f"{name} takes {len(var.type[1])} argument(s), "
                               f"got {len(expr.args)}", expr)
                codes = []
                for arg, ptype in zip(expr.args, var.type[1]):
                    code, typ = self.gen_expr(arg, expected=ptype)
                    self.check_assignable(ptype, typ, arg)
                    codes.append(self.cast(code, typ, ptype))
                return f"{var.c_name}({', '.join(codes)})", var.type[2]
            builtin = self.gen_builtin(name, expr)
            if builtin is not None:
                return builtin
            if name in self.generic_fns:
                arg_types = []
                codes = []
                for arg in expr.args:
                    code, typ = self.gen_expr(arg)
                    codes.append((arg, code, typ))
                    arg_types.append(typ)
                decl = self.instantiate_generic_fn(name, arg_types, expr)
                call_codes = []
                for (arg, code, typ), (_, ptype, _) in zip(
                        codes, decl.resolved_params):
                    self.check_assignable(ptype, typ, arg)
                    call_codes.append(self.cast(code, typ, ptype))
                return f"blood_fn_{decl.name}({', '.join(call_codes)})", \
                    decl.resolved_ret
            if name not in self.functions:
                self.error(f"undefined function '{name}'" + self.suggest(name, self.visible_names()), func)
            return self.call_function(self.functions[name], expr)
        code, typ = self.gen_expr(func)
        if is_closure(typ):
            codes = []
            for arg, ptype in zip(expr.args, typ[1]):
                arg_code, arg_type = self.gen_expr(arg, expected=ptype)
                self.check_assignable(ptype, arg_type, arg)
                codes.append(self.cast(arg_code, arg_type, ptype))
            tmp = self.fresh("closure_call")
            return (f"({code}).fn(({code}).env"
                    f"{', ' + ', '.join(codes) if codes else ''})", typ[2])
        if is_fn(typ):
            codes = []
            for arg, ptype in zip(expr.args, typ[1]):
                arg_code, arg_type = self.gen_expr(arg, expected=ptype)
                self.check_assignable(ptype, arg_type, arg)
                codes.append(self.cast(arg_code, arg_type, ptype))
            return f"({code})({', '.join(codes)})", typ[2]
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


def generate(program, filename=None, test_mode=False, target="native"):
    return CodeGen(program, filename, test_mode, target).generate()
