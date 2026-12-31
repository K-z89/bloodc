from dataclasses import dataclass

from .errors import BloodError

KEYWORDS = {
    "fn", "pub", "let", "mut", "if", "else", "while", "for", "in", "loop",
    "break", "continue", "return", "struct", "enum", "match", "true",
    "false", "const", "type", "needs", "fails", "test", "assert", "move",
    "view", "where", "as", "use", "import", "impl", "self",
}

MULTI = [
    "<<=", ">>=", "..=", "->", "=>", "==", "!=", "<=", ">=", "&&", "||",
    "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<", ">>", "..", "::",
]
SINGLE = set("(){}[],;:.+-*/%=!&|^~?@<>")


@dataclass
class Token:
    kind: str
    value: object
    line: int
    col: int
    suffix: str = ""


def tokenize(source, filename=None):
    tokens = []
    i = 0
    line = 1
    col = 1
    n = len(source)

    def err(msg, ln=None, cl=None):
        raise BloodError(msg, ln or line, cl or col, filename)

    def advance(count=1):
        nonlocal i, line, col
        for _ in range(count):
            if i < n and source[i] == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

    while i < n:
        ch = source[i]
        if ch in " \t\r\n":
            advance()
            continue
        if source.startswith("//", i):
            while i < n and source[i] != "\n":
                advance()
            continue
        if source.startswith("/*", i):
            start_line, start_col = line, col
            advance(2)
            depth = 1
            while i < n and depth:
                if source.startswith("/*", i):
                    depth += 1
                    advance(2)
                elif source.startswith("*/", i):
                    depth -= 1
                    advance(2)
                else:
                    advance()
            if depth:
                err("unterminated block comment", start_line, start_col)
            continue

        start_line, start_col = line, col

        if ch == '"' or (ch == "b" and i + 1 < n and source[i + 1] == '"'):
            if ch == "b":
                advance()
            advance()
            chars = []
            while i < n and source[i] != '"':
                if source[i] == "\n":
                    err("unterminated string literal", start_line, start_col)
                if source[i] == "\\":
                    advance()
                    if i >= n:
                        break
                    esc = source[i]
                    chars.append({
                        "n": "\n", "t": "\t", "r": "\r", "0": "\0", "e": "\x1b",
                        "\\": "\\", '"': '"', "'": "'",
                    }.get(esc, esc))
                    advance()
                else:
                    chars.append(source[i])
                    advance()
            if i >= n:
                err("unterminated string literal", start_line, start_col)
            advance()
            tokens.append(Token("str", "".join(chars), start_line, start_col))
            continue

        if ch.isdigit():
            start = i
            is_float = False
            if source.startswith(("0x", "0X"), i):
                advance(2)
                while i < n and (source[i] in "0123456789abcdefABCDEF_"):
                    advance()
                text = source[start:i].replace("_", "")
                suffix = ""
                while i < n and (source[i].isalnum()):
                    suffix += source[i]
                    advance()
                tokens.append(Token("int", int(text, 16), start_line, start_col, suffix))
                continue
            while i < n and (source[i].isdigit() or source[i] == "_"):
                advance()
            if i < n and source[i] == "." and i + 1 < n and source[i + 1].isdigit():
                is_float = True
                advance()
                while i < n and (source[i].isdigit() or source[i] == "_"):
                    advance()
            if i < n and source[i] in "eE":
                j = i + 1
                if j < n and source[j] in "+-":
                    j += 1
                if j < n and source[j].isdigit():
                    is_float = True
                    advance(j - i)
                    while i < n and source[i].isdigit():
                        advance()
            text = source[start:i].replace("_", "")
            suffix = ""
            while i < n and source[i].isalnum():
                suffix += source[i]
                advance()
            if is_float:
                tokens.append(Token("float", float(text), start_line, start_col, suffix))
            else:
                tokens.append(Token("int", int(text), start_line, start_col, suffix))
            continue

        if ch == "'" and i + 1 < n and (source[i+1].isalpha() or source[i+1] == "_"):
            advance()
            start = i
            while i < n and (source[i].isalnum() or source[i] == "_"):
                advance()
            tokens.append(Token("label", source[start:i], start_line, start_col))
            continue

        if ch.isalpha() or ch == "_":
            start = i
            while i < n and (source[i].isalnum() or source[i] == "_"):
                advance()
            word = source[start:i]
            kind = word if word in KEYWORDS else "ident"
            tokens.append(Token(kind, word, start_line, start_col))
            continue

        matched = False
        for op in MULTI:
            if source.startswith(op, i):
                tokens.append(Token(op, op, start_line, start_col))
                advance(len(op))
                matched = True
                break
        if matched:
            continue
        if ch in SINGLE:
            tokens.append(Token(ch, ch, start_line, start_col))
            advance()
            continue
        err(f"unexpected character {ch!r}")

    tokens.append(Token("eof", None, line, col))
    return tokens
