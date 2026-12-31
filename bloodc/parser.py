from dataclasses import dataclass, field

from .errors import BloodError
from .lexer import tokenize


@dataclass
class Node:
    line: int = 0
    col: int = 0


@dataclass
class Program(Node):
    decls: list = field(default_factory=list)


@dataclass
class FnDecl(Node):
    name: str = ""
    type_params: list = field(default_factory=list)
    params: list = field(default_factory=list)
    ret: object = None
    body: object = None
    public: bool = False


@dataclass
class Param(Node):
    name: str = ""
    type: object = None
    mut: bool = False


@dataclass
class StructDecl(Node):
    name: str = ""
    type_params: list = field(default_factory=list)
    fields: list = field(default_factory=list)


@dataclass
class EnumDecl(Node):
    name: str = ""
    type_params: list = field(default_factory=list)
    variants: list = field(default_factory=list)


@dataclass
class ConstDecl(Node):
    name: str = ""
    type: object = None
    value: object = None


@dataclass
class TypeAlias(Node):
    name: str = ""
    type: object = None
    predicate: object = None


@dataclass
class TestDecl(Node):
    name: str = ""
    body: object = None


@dataclass
class ImplDecl(Node):
    name: str = ""
    methods: list = field(default_factory=list)


@dataclass
class ImportDecl(Node):
    path: str = ""


@dataclass
class TupleLit(Node):
    items: list = field(default_factory=list)


@dataclass
class Closure(Node):
    params: list = field(default_factory=list)
    ret: object = None
    body: object = None


@dataclass
class Try(Node):
    expr: object = None


@dataclass
class TypeRef(Node):
    name: str = ""
    args: list = field(default_factory=list)
    elem: object = None


@dataclass
class Block(Node):
    stmts: list = field(default_factory=list)
    tail: object = None


@dataclass
class Let(Node):
    name: str = ""
    names: list = field(default_factory=list)
    type: object = None
    value: object = None
    mut: bool = False


@dataclass
class ExprStmt(Node):
    expr: object = None


@dataclass
class Return(Node):
    value: object = None


@dataclass
class If(Node):
    cond: object = None
    then: object = None
    otherwise: object = None


@dataclass
class While(Node):
    cond: object = None
    body: object = None
    label: object = None


@dataclass
class For(Node):
    var: str = ""
    iterable: object = None
    body: object = None
    label: object = None
    names: list = field(default_factory=list)


@dataclass
class Loop(Node):
    body: object = None
    label: object = None


@dataclass
class Break(Node):
    label: object = None


@dataclass
class Continue(Node):
    label: object = None


@dataclass
class Assert(Node):
    expr: object = None


@dataclass
class Assign(Node):
    target: object = None
    op: str = "="
    value: object = None


@dataclass
class BinOp(Node):
    op: str = ""
    left: object = None
    right: object = None


@dataclass
class Unary(Node):
    op: str = ""
    expr: object = None


@dataclass
class Call(Node):
    func: object = None
    args: list = field(default_factory=list)
    mut_args: list = field(default_factory=list)


@dataclass
class FieldAccess(Node):
    obj: object = None
    name: str = ""


@dataclass
class Index(Node):
    obj: object = None
    index: object = None


@dataclass
class Slice(Node):
    obj: object = None
    start: object = None
    end: object = None


@dataclass
class Ident(Node):
    name: str = ""


@dataclass
class Literal(Node):
    value: object = None
    kind: str = ""
    suffix: str = ""


@dataclass
class ArrayLit(Node):
    items: list = field(default_factory=list)


@dataclass
class StructLit(Node):
    name: str = ""
    fields: list = field(default_factory=list)


@dataclass
class VariantLit(Node):
    enum_name: object = None
    variant: str = ""
    arg: object = None


@dataclass
class Match(Node):
    scrutinee: object = None
    arms: list = field(default_factory=list)


@dataclass
class Arm(Node):
    pattern: object = None
    body: object = None
    guard: object = None


@dataclass
class Pattern(Node):
    kind: str = ""
    value: object = None
    bind: object = None
    alternatives: list = field(default_factory=list)


@dataclass
class Range(Node):
    start: object = None
    end: object = None
    inclusive: bool = False


ASSIGN_OPS = {"=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>="}
PRECEDENCE = [
    {"||"},
    {"&&"},
    {"|"},
    {"^"},
    {"&"},
    {"==", "!="},
    {"<", ">", "<=", ">="},
    {"<<", ">>"},
    {"+", "-"},
    {"*", "/", "%"},
]


class Parser:
    def __init__(self, source, filename=None):
        self.tokens = tokenize(source, filename)
        self.pos = 0
        self.filename = filename

    @property
    def cur(self):
        return self.tokens[self.pos]

    def peek(self, offset=1):
        idx = min(self.pos + offset, len(self.tokens) - 1)
        return self.tokens[idx]

    def advance(self):
        tok = self.cur
        if tok.kind != "eof":
            self.pos += 1
        return tok

    def check(self, *kinds):
        return self.cur.kind in kinds

    def match(self, *kinds):
        if self.check(*kinds):
            return self.advance()
        return None

    def expect(self, kind, what=None):
        if not self.check(kind):
            self.error(f"expected {what or repr(kind)}, found {self.describe(self.cur)}")
        return self.advance()

    def describe(self, tok):
        if tok.kind == "eof":
            return "end of file"
        return repr(tok.value if tok.value is not None else tok.kind)

    def error(self, message, tok=None):
        tok = tok or self.cur
        raise BloodError(message, tok.line, tok.col, self.filename)

    def node(self, cls, tok, **kwargs):
        return cls(line=tok.line, col=tok.col, **kwargs)

    def parse(self):
        decls = []
        while not self.check("eof"):
            decl = self.parse_decl()
            if decl is not None:
                decls.append(decl)
        return Program(decls=decls)

    def skip_attributes(self):
        while self.check("@"):
            self.advance()
            self.expect("ident", "attribute name")
            while self.match("."):
                self.expect("ident", "attribute name")
            if self.check("("):
                self.skip_balanced("(", ")")

    def skip_balanced(self, open_kind, close_kind):
        self.expect(open_kind)
        depth = 1
        while depth:
            if self.check("eof"):
                self.error(f"unterminated {open_kind}")
            tok = self.advance()
            if tok.kind == open_kind:
                depth += 1
            elif tok.kind == close_kind:
                depth -= 1

    def parse_decl(self):
        self.skip_attributes()
        if self.check("import") and self.peek().kind == "str":
            start = self.advance()
            path = self.advance().value
            self.match(";")
            return self.node(ImportDecl, start, path=path)
        if self.match("use", "import"):
            while not self.check(";", "eof"):
                self.advance()
            self.match(";")
            return None
        if self.check("impl"):
            return self.parse_impl()
        public = bool(self.match("pub"))
        if self.check("fn"):
            return self.parse_fn(public)
        if self.check("struct"):
            return self.parse_struct()
        if self.check("enum"):
            return self.parse_enum()
        if self.check("const"):
            return self.parse_const()
        if self.check("type"):
            return self.parse_type_alias()
        if self.check("test"):
            return self.parse_test()
        self.error(f"expected a declaration, found {self.describe(self.cur)}")

    def parse_type_params(self):
        params = []
        if self.match("<"):
            while not self.check(">"):
                params.append(self.expect("ident", "type parameter").value)
                if not self.match(","):
                    break
            self.expect(">")
        return params

    def parse_impl(self):
        start = self.expect("impl")
        self.parse_type_params()
        name = self.expect("ident", "type name").value
        if self.check("<"):
            self.skip_balanced("<", ">")
        self.expect("{")
        methods = []
        while not self.check("}"):
            self.skip_attributes()
            public = bool(self.match("pub"))
            methods.append(self.parse_fn(public))
        self.expect("}")
        return self.node(ImplDecl, start, name=name, methods=methods)

    def parse_fn(self, public):
        start = self.expect("fn")
        name = self.expect("ident", "function name").value
        type_params = self.parse_type_params()
        self.expect("(")
        params = []
        while not self.check(")"):
            pstart = self.cur
            mut = bool(self.match("mut"))
            self.match("move")
            if self.check("self"):
                self.advance()
                params.append(self.node(Param, pstart, name="self", type=None, mut=mut))
                if not self.match(","):
                    break
                continue
            pname = self.expect("ident", "parameter name").value
            self.expect(":", "':' after parameter name")
            ptype = self.parse_type()
            params.append(self.node(Param, pstart, name=pname, type=ptype, mut=mut))
            if not self.match(","):
                break
        self.expect(")")
        ret = None
        if self.match("->"):
            ret = self.parse_type()
        while self.check("needs", "fails"):
            self.advance()
            if self.check("{"):
                self.skip_balanced("{", "}")
        body = self.parse_block()
        return self.node(FnDecl, start, name=name, params=params, ret=ret,
                         body=body, public=public, type_params=type_params)

    def parse_struct(self):
        start = self.expect("struct")
        name = self.expect("ident", "struct name").value
        type_params = self.parse_type_params()
        self.expect("{")
        fields = []
        while not self.check("}"):
            self.skip_attributes()
            if self.check("}"):
                break
            fname = self.expect("ident", "field name").value
            self.expect(":")
            fields.append((fname, self.parse_type()))
            self.match(",")
            self.match(";")
        self.expect("}")
        return self.node(StructDecl, start, name=name, fields=fields, type_params=type_params)

    def parse_enum(self):
        start = self.expect("enum")
        name = self.expect("ident", "enum name").value
        type_params = self.parse_type_params()
        self.expect("{")
        variants = []
        while not self.check("}"):
            vname = self.expect("ident", "variant name").value
            payload = None
            if self.match("("):
                payload = self.parse_type()
                self.expect(")")
            variants.append((vname, payload))
            self.match(",")
            self.match(";")
        self.expect("}")
        return self.node(EnumDecl, start, name=name, variants=variants, type_params=type_params)

    def parse_const(self):
        start = self.expect("const")
        name = self.expect("ident", "constant name").value
        ctype = None
        if self.match(":"):
            ctype = self.parse_type()
        self.expect("=")
        value = self.parse_expr()
        self.match(";")
        return self.node(ConstDecl, start, name=name, type=ctype, value=value)

    def parse_type_alias(self):
        start = self.expect("type")
        name = self.expect("ident", "type name").value
        self.expect("=")
        base = self.parse_type()
        predicate = None
        if self.match("where"):
            predicate = self.parse_expr()
        self.match(";")
        return self.node(TypeAlias, start, name=name, type=base, predicate=predicate)

    def parse_test(self):
        start = self.expect("test")
        name_tok = self.expect("str", "test name string")
        if self.check("("):
            self.skip_balanced("(", ")")
        body = self.parse_block()
        return self.node(TestDecl, start, name=name_tok.value, body=body)

    def parse_type(self):
        start = self.cur
        if self.match("view"):
            return self.parse_type()
        if self.match("["):
            elem = self.parse_type()
            if self.match(";"):
                while not self.check("]"):
                    self.advance()
            self.expect("]")
            return self.node(TypeRef, start, name="slice", elem=elem)
        if self.check("fn"):
            self.advance()
            self.expect("(")
            params = []
            while not self.check(")"):
                params.append(self.parse_type())
                if not self.match(","):
                    break
            self.expect(")")
            ret = None
            if self.match("->"):
                ret = self.parse_type()
            return self.node(TypeRef, start, name="fn", args=params, elem=ret)
        if self.match("("):
            if self.match(")"):
                return self.node(TypeRef, start, name="void")
            inner = self.parse_type()
            if self.match(","):
                items = [inner]
                while not self.check(")"):
                    items.append(self.parse_type())
                    if not self.match(","):
                        break
                self.expect(")")
                return self.node(TypeRef, start, name="tuple", args=items)
            self.expect(")")
            return inner
        name = self.expect("ident", "type name").value
        while self.check("."):
            self.advance()
            name = self.expect("ident", "type name").value
        args = []
        if self.check("<"):
            self.advance()
            while not self.check(">"):
                args.append(self.parse_type())
                if not self.match(","):
                    break
            self.expect(">")
        return self.node(TypeRef, start, name=name, args=args)

    def parse_block(self):
        start = self.expect("{")
        stmts = []
        tail = None
        while not self.check("}"):
            if self.check("eof"):
                self.error("unterminated block", start)
            stmt = self.parse_stmt()
            if stmt is None:
                continue
            self.match(";")
            if self.check("}") and isinstance(stmt, ExprStmt):
                tail = stmt.expr
            else:
                stmts.append(stmt)
        self.expect("}")
        return self.node(Block, start, stmts=stmts, tail=tail)

    def parse_stmt(self):
        tok = self.cur
        if self.match(";"):
            return None
        if self.check("let"):
            self.advance()
            mut = bool(self.match("mut"))
            if self.match("("):
                names = []
                while not self.check(")"):
                    names.append(self.expect("ident", "variable name").value)
                    if not self.match(","):
                        break
                self.expect(")")
                self.expect("=", "'=' in let binding")
                value = self.parse_expr()
                return self.node(Let, tok, name="", names=names, type=None,
                                 value=value, mut=mut)
            name = self.expect("ident", "variable name").value
            vtype = None
            if self.match(":"):
                vtype = self.parse_type()
            self.expect("=", "'=' in let binding")
            value = self.parse_expr()
            return self.node(Let, tok, name=name, type=vtype, value=value, mut=mut)
        if self.check("return"):
            self.advance()
            if self.check(";", "}"):
                return self.node(Return, tok, value=None)
            return self.node(Return, tok, value=self.parse_expr())
        if self.check("break"):
            self.advance()
            label = self.advance().value if self.check("label") else None
            return self.node(Break, tok, label=label)
        if self.check("continue"):
            self.advance()
            label = self.advance().value if self.check("label") else None
            return self.node(Continue, tok, label=label)
        label = None
        if self.check("label") and self.peek().kind == ":":
            label = self.advance().value
            self.advance()
        if self.check("assert"):
            self.advance()
            return self.node(Assert, tok, expr=self.parse_expr())
        if self.check("while"):
            self.advance()
            cond = self.parse_expr(no_struct=True)
            body = self.parse_block()
            return self.node(While, tok, cond=cond, body=body, label=label)
        if self.check("loop"):
            self.advance()
            return self.node(Loop, tok, body=self.parse_block(), label=label)
        if self.check("for"):
            self.advance()
            names = []
            if self.match("("):
                while not self.check(")"):
                    names.append(self.expect("ident", "variable name").value)
                    if not self.match(","):
                        break
                self.expect(")")
                var_name = ""
            elif self.check("ident"):
                var_name = self.advance().value
            else:
                self.error("expected loop variable")
            self.expect("in")
            iterable = self.parse_expr(no_struct=True)
            body = self.parse_block()
            return self.node(For, tok, var=var_name, iterable=iterable,
                             body=body, label=label, names=names)
        expr = self.parse_expr()
        if self.cur.kind in ASSIGN_OPS:
            op = self.advance().kind
            value = self.parse_expr()
            return self.node(Assign, tok, target=expr, op=op, value=value)
        return self.node(ExprStmt, tok, expr=expr)

    def parse_expr(self, no_struct=False):
        return self.parse_binary(0, no_struct)

    def parse_binary(self, level, no_struct=False):
        if level >= len(PRECEDENCE):
            return self.parse_range(no_struct)
        left = self.parse_binary(level + 1, no_struct)
        while self.cur.kind in PRECEDENCE[level]:
            op_tok = self.advance()
            right = self.parse_binary(level + 1, no_struct)
            left = self.node(BinOp, op_tok, op=op_tok.kind, left=left, right=right)
        return left

    def parse_range(self, no_struct=False):
        left = self.parse_unary(no_struct)
        if self.check("..", "..="):
            op = self.advance()
            right = self.parse_unary(no_struct)
            return self.node(Range, op, start=left, end=right,
                             inclusive=op.kind == "..=")
        return left

    def parse_unary(self, no_struct=False):
        tok = self.cur
        if self.check("!", "-", "~"):
            op = self.advance().kind
            return self.node(Unary, tok, op=op, expr=self.parse_unary(no_struct))
        return self.parse_postfix(no_struct)

    def parse_postfix(self, no_struct=False):
        expr = self.parse_primary(no_struct)
        while True:
            tok = self.cur
            same_line = self.pos == 0 or self.tokens[self.pos - 1].line == tok.line
            chained_method = self.check(".") and self.peek().kind == "ident" \
                and self.peek().value[:1].islower()
            if not same_line and not chained_method:
                break
            if self.check(".") and self.peek().kind == "ident":
                self.advance()
                name = self.advance().value
                expr = self.node(FieldAccess, tok, obj=expr, name=name)
                continue
            if self.check(".") and self.peek().kind == "int":
                self.advance()
                name = str(self.advance().value)
                expr = self.node(FieldAccess, tok, obj=expr, name=name)
                continue
            if self.check("("):
                args, mut_args = self.parse_args()
                expr = self.node(Call, tok, func=expr, args=args, mut_args=mut_args)
                continue
            if self.check("["):
                self.advance()
                if self.check(".."):
                    self.advance()
                    end = None
                    if not self.check("]"):
                        end = self.parse_expr()
                    self.expect("]")
                    expr = self.node(Slice, tok, obj=expr, start=None, end=end)
                    continue
                first = self.parse_expr()
                if isinstance(first, Range):
                    self.expect("]")
                    expr = self.node(Slice, tok, obj=expr, start=first.start,
                                     end=first.end)
                    continue
                if self.check(".."):
                    self.advance()
                    end = None
                    if not self.check("]"):
                        end = self.parse_expr()
                    self.expect("]")
                    expr = self.node(Slice, tok, obj=expr, start=first, end=end)
                    continue
                self.expect("]")
                expr = self.node(Index, tok, obj=expr, index=first)
                continue
            if self.check("?"):
                self.advance()
                expr = self.node(Try, tok, expr=expr)
                continue
            if self.check("as"):
                self.advance()
                target = self.parse_type()
                expr = self.node(Call, tok,
                                 func=self.node(FieldAccess, tok, obj=expr,
                                                name=f"to_{target.name}"),
                                 args=[], mut_args=[])
                continue
            break
        return expr

    def parse_args(self):
        self.expect("(")
        args = []
        mut_args = []
        while not self.check(")"):
            mut = bool(self.match("mut"))
            self.match("move")
            args.append(self.parse_expr())
            mut_args.append(mut)
            if not self.match(","):
                break
        self.expect(")")
        return args, mut_args

    def parse_primary(self, no_struct=False):
        tok = self.cur
        if self.check("int", "float", "str"):
            self.advance()
            kind = {"int": "int", "float": "float", "str": "str"}[tok.kind]
            if kind == "str" and ("{" in tok.value or "}}" in tok.value):
                return self.interpolate(tok, tok.value)
            return self.node(Literal, tok, value=tok.value, kind=kind, suffix=tok.suffix)
        if self.check("true", "false"):
            self.advance()
            return self.node(Literal, tok, value=tok.kind == "true", kind="bool")
        if self.check("if"):
            return self.parse_if()
        if self.check("match"):
            return self.parse_match()
        if self.check("{"):
            return self.parse_block()
        if self.check("("):
            self.advance()
            if self.match(")"):
                return self.node(Literal, tok, value=None, kind="void")
            expr = self.parse_expr()
            if self.match(","):
                items = [expr]
                while not self.check(")"):
                    items.append(self.parse_expr())
                    if not self.match(","):
                        break
                self.expect(")")
                return self.node(TupleLit, tok, items=items)
            self.expect(")")
            return expr
        if self.check("|", "||"):
            return self.parse_closure()
        if self.check("["):
            self.advance()
            items = []
            while not self.check("]"):
                items.append(self.parse_expr())
                if not self.match(","):
                    break
            self.expect("]")
            return self.node(ArrayLit, tok, items=items)
        if self.check("."):
            self.advance()
            variant = self.expect("ident", "variant name").value
            arg = None
            if self.check("("):
                args, _ = self.parse_args()
                if len(args) != 1:
                    self.error("variant takes exactly one payload value", tok)
                arg = args[0]
            elif self.check("{"):
                self.skip_balanced("{", "}")
            return self.node(VariantLit, tok, enum_name=None, variant=variant, arg=arg)
        if self.check("self"):
            self.advance()
            return self.node(Ident, tok, name="self")
        if self.check("ident"):
            name = self.advance().value
            if not no_struct and self.check("{") and self.peek().kind == "ident" \
                    and self.peek(2).kind == ":":
                self.advance()
                fields = []
                while not self.check("}"):
                    fname = self.expect("ident", "field name").value
                    self.expect(":")
                    fields.append((fname, self.parse_expr()))
                    if not self.match(","):
                        break
                self.expect("}")
                return self.node(StructLit, tok, name=name, fields=fields)
            if self.check(".") and self.peek().kind == "ident" \
                    and name[:1].isupper() and self.peek().value[:1].isupper():
                self.advance()
                variant = self.advance().value
                arg = None
                if self.check("("):
                    args, _ = self.parse_args()
                    if len(args) != 1:
                        self.error("variant takes exactly one payload value", tok)
                    arg = args[0]
                return self.node(VariantLit, tok, enum_name=name,
                                 variant=variant, arg=arg)
            return self.node(Ident, tok, name=name)
        self.error(f"expected an expression, found {self.describe(tok)}")

    def interpolate(self, tok, value):
        parts = []
        buf = ""
        i = 0
        while i < len(value):
            if value.startswith("{{", i):
                buf += "{"
                i += 2
            elif value.startswith("}}", i):
                buf += "}"
                i += 2
            elif value[i] == "{":
                end = value.find("}", i)
                if end == -1:
                    self.error("unterminated '{' in string interpolation", tok)
                if buf:
                    parts.append(self.node(Literal, tok, value=buf, kind="str"))
                    buf = ""
                inner = value[i + 1:end].strip()
                sub = Parser(inner, self.filename)
                expr = sub.parse_expr()
                parts.append(self.node(
                    Call, tok,
                    func=self.node(Ident, tok, name="to_str"),
                    args=[expr], mut_args=[False]))
                i = end + 1
            else:
                buf += value[i]
                i += 1
        if buf or not parts:
            parts.append(self.node(Literal, tok, value=buf, kind="str"))
        result = parts[0]
        for part in parts[1:]:
            result = self.node(BinOp, tok, op="+", left=result, right=part)
        return result

    def parse_closure(self):
        tok = self.cur
        params = []
        if self.match("||"):
            pass
        else:
            self.expect("|")
            while not self.check("|"):
                pstart = self.cur
                pname = self.expect("ident", "parameter name").value
                ptype = None
                if self.match(":"):
                    ptype = self.parse_type()
                params.append(self.node(Param, pstart, name=pname, type=ptype))
                if not self.match(","):
                    break
            self.expect("|")
        ret = None
        if self.match("->"):
            ret = self.parse_type()
        if self.check("{"):
            body = self.parse_block()
        else:
            body = self.parse_expr()
        return self.node(Closure, tok, params=params, ret=ret, body=body)

    def parse_if(self):
        tok = self.expect("if")
        cond = self.parse_expr(no_struct=True)
        then = self.parse_block()
        otherwise = None
        if self.match("else"):
            if self.check("if"):
                otherwise = self.parse_if()
            else:
                otherwise = self.parse_block()
        return self.node(If, tok, cond=cond, then=then, otherwise=otherwise)

    def parse_match(self):
        tok = self.expect("match")
        scrutinee = self.parse_expr(no_struct=True)
        self.expect("{")
        arms = []
        while not self.check("}"):
            pattern = self.parse_pattern()
            guard = None
            if self.match("if"):
                guard = self.parse_expr(no_struct=True)
            self.expect("=>")
            if self.check("{"):
                body = self.parse_block()
            elif self.check("assert", "return", "break", "continue"):
                body = self.parse_stmt()
            else:
                body = self.parse_expr()
            arms.append(self.node(Arm, tok, pattern=pattern, body=body,
                                  guard=guard))
            self.match(",")
        self.expect("}")
        return self.node(Match, tok, scrutinee=scrutinee, arms=arms)

    def parse_pattern(self):
        tok = self.cur
        first = self.parse_single_pattern()
        alternatives = [first]
        while self.match("|"):
            alternatives.append(self.parse_single_pattern())
        if len(alternatives) == 1:
            return first
        return self.node(Pattern, tok, kind="or", alternatives=alternatives)

    def parse_single_pattern(self):
        tok = self.cur
        if self.check("ident") and tok.value == "_":
            self.advance()
            return self.node(Pattern, tok, kind="wildcard")
        if self.check("."):
            self.advance()
            variant = self.expect("ident", "variant name").value
            bind = None
            if self.match("("):
                if self.check("ident"):
                    bind = self.advance().value
                elif self.check("ident") and self.cur.value == "_":
                    self.advance()
                else:
                    self.parse_pattern()
                self.expect(")")
            elif self.check("{"):
                self.skip_balanced("{", "}")
            return self.node(Pattern, tok, kind="variant", value=variant, bind=bind)
        if self.check("int", "str", "true", "false"):
            self.advance()
            value = tok.value if tok.kind in ("int", "str") else tok.kind == "true"
            if tok.kind == "int" and self.check("..", "..="):
                inclusive = self.advance().kind == "..="
                neg = bool(self.match("-"))
                end = self.expect("int", "range pattern end").value
                return self.node(Pattern, tok, kind="range",
                                 value=(value, -end if neg else end, inclusive))
            return self.node(Pattern, tok, kind="literal", value=value)
        if self.check("-") and self.peek().kind == "int":
            self.advance()
            value = -self.advance().value
            if self.check("..", "..="):
                inclusive = self.advance().kind == "..="
                neg = bool(self.match("-"))
                end = self.expect("int", "range pattern end").value
                return self.node(Pattern, tok, kind="range",
                                 value=(value, -end if neg else end, inclusive))
            return self.node(Pattern, tok, kind="literal", value=value)
        if self.check("ident"):
            name = self.advance().value
            if name[:1].isupper():
                bind = None
                if self.match("("):
                    if self.check("ident"):
                        bind = self.advance().value
                    self.expect(")")
                return self.node(Pattern, tok, kind="variant", value=name, bind=bind)
            return self.node(Pattern, tok, kind="bind", bind=name)
        self.error(f"expected a pattern, found {self.describe(tok)}")


def parse(source, filename=None):
    return Parser(source, filename).parse()
