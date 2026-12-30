<div align="center">

![bloodc banner](assets/banner.webp)

# 🩸 bloodc 🩸

### ✨ A tiny, cute & mighty compiler for the Blood core language ✨

**Write Blood 🩸 → get native code ⚡ or WebAssembly 🌐**

[![CI](https://github.com/K-z89/bloodc/actions/workflows/ci.yml/badge.svg)](https://github.com/K-z89/bloodc/actions/workflows/ci.yml)
![version](https://img.shields.io/badge/version-0.3.0-red)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![tests](https://img.shields.io/badge/tests-39%20passing-brightgreen)
![license](https://img.shields.io/badge/license-MIT-purple)
![wasm](https://img.shields.io/badge/WebAssembly-ready-orange)

<img src="assets/logo.webp" width="180" alt="bloodc mascot">

*Meet the bloodc mascot — small, red, and very serious about types.* 🥹

</div>

---

## 🌈 What is this?

`bloodc` is a compiler written in Python 🐍 that turns **Blood** source code
into a **native executable** ⚡ (through C99) or a **WebAssembly module** 🌐.

> 💡 **Scope, honestly:** Blood (by Anomaly, the OpenCode team) is an early
> pre-alpha language with a huge surface — typed effects, model checking,
> property tests, SIMD, a native UI library, and a 3.6M-line codebase.
> Reimplementing all of that is not a weekend project. `bloodc` implements a
> complete compiler pipeline — lexer 🔤, parser 🌳, semantic/type checking
> 🔍, and native code generation 🏭 — for a well-defined **core subset** of
> the language: the parts you need to write real programs in Blood syntax
> today. It is an independent, unofficial project and is not affiliated with
> Anomaly.

---

## 🚀 Quick start

```sh
git clone https://github.com/K-z89/bloodc
cd bloodc
python3 -m bloodc examples/hello.blood -o hello
./hello
```

```text
Hello from Blood!
Salam, Kian
```

🎉 That's it. No build system, no dependencies — just Python 3.10+ and a C
compiler (`cc`/`gcc`/`clang`).

### 🧰 Handy commands

| Command | What it does |
| --- | --- |
| `bloodc app.blood -o app` | ⚡ Compile to a native executable |
| `bloodc app.blood --target wasm -o app.wasm` | 🌐 Compile to WebAssembly |
| `node tools/run-wasm.mjs app.wasm` | ▶️ Run the WebAssembly module |
| `bloodc app.blood --test` | 🧪 Run the file's `test` blocks |
| `bloodc app.blood --check` | 🔍 Type-check only |
| `bloodc repl` | 💬 Interactive REPL |
| `bloodc app.blood --fmt` | 💅 Format the file |
| `bloodc app.blood --emit-c app.c` | 👀 See the generated C |
| `bloodc app.blood --emit-ast` | 🌳 Print the AST as JSON |

Install it as a command with `pip install .` 📦

---

## 🍭 A taste of Blood

```blood
struct Vault {
    balance: u64,
    locked: bool,
}

enum Action {
    Deposit(u64),
    Withdraw(u64),
    Lock,
}

fn apply(mut v: Vault, action: Action) {
    match action {
        .Deposit(n) => { if !v.locked { v.balance += n } }
        .Withdraw(n) => {
            if !v.locked && v.balance >= n { v.balance -= n }
        }
        .Lock => { v.locked = true }
    }
}

pub fn main() {
    let mut vault = Vault { balance: 0u64, locked: false }
    apply(mut vault, .Deposit(100u64))
    apply(mut vault, .Lock)
    apply(mut vault, .Withdraw(50u64))
    println(vault.balance)   // 100 🔒
}

test "locked vault keeps its balance" {
    let mut vault = Vault { balance: 10u64, locked: true }
    apply(mut vault, .Withdraw(10u64))
    assert vault.balance == 10u64
}
```

### 🎁 And the fancy stuff

```blood
pub fn main() {
    let mut scores: Map<str, i64> = Map.new()
    for name in ["kian", "sara", "reza", "kian", "sara", "kian"] {
        scores.set(name, scores.get_or(name, 0) + 1)
    }
    for name in scores.keys() {
        println("{name}: {scores.get_or(name, 0)}")   // 🗺️ interpolation!
    }

    let numbers = [5, 3, 8, 1, 9, 2]
    let total = numbers
        .map(|x: i64| x * 2)          // 🪄 closures
        .filter(|x: i64| x > 8)
        .fold(0, |acc: i64, x: i64| acc + x)
    println(total)                     // 44 ✨
}
```

---

## 🎨 Feature zoo

| | Feature | Example |
| --- | --- | --- |
| 🧬 | **Generics** with inference | `fn identity<T>(x: T) -> T`, `Box<T>` |
| 🛠️ | **`impl` methods** | `box.map(\|x: i64\| x + 1).get()` |
| 🪄 | **Capturing closures** | `\|x: i64\| x * factor` |
| ❓ | **`Option` / `Result` + `?`** | `let n = parse_positive(s)?` |
| 🗺️ | **Hash maps** | `Map<str, i64>` |
| 💬 | **String interpolation** | `"Salam {name}!"` |
| 🎭 | **Enums & pattern matching** | `match action { .Lock => ... }` |
| 📦 | **Structs & `mut` params** | `apply(mut vault, .Lock)` |
| 🧮 | **Refinement types** | `type Month = u8 where self >= 1 && self <= 12` |
| 🍰 | **Tuples & destructuring** | `let (q, r) = (17 / 5, 17 % 5)` |
| 🧺 | **Arrays & slices** | `xs[1..4]`, `xs.map(...)`, `xs.sort()` |
| 📚 | **Standard library** | files 📁, math 🔢, strings 🔤, `args()`, `input()` |
| 🧩 | **Multi-file modules** | `import "mathlib.blood"` |
| 🌐 | **WebAssembly output** | `--target wasm` |
| 💬 | **REPL** | `bloodc repl` |
| 🧪 | **Built-in tests** | `test "name" { assert ... }` |
| 🔍 | **Friendly errors** | source line + caret 👉 |
| ⚡ | **Constant folding** | `20 + 22` folds at compile time |

<details>
<summary>📖 The full language tour (click to expand)</summary>

- **Functions** — `fn` / `pub fn`, recursion, implicit return of the last
  expression, explicit `return`, `needs { ... }` / `fails { ... }` effect
  clauses (parsed; not yet enforced)
- **Types** — `i8`–`i64`, `u8`–`u64`, `f32`, `f64`, `bool`, `str`, numeric
  suffixes (`60u64`), casts with `.to_i64()` / `as`, type aliases, and
  refinement types with compile-time checking of literals
- **Variables** — `let`, `let mut`, type annotations, immutability checking,
  shadowing-safe scopes, `const` declarations, tuple destructuring
- **Control flow** — `if` / `else if` / `else` as statement and expression,
  `while`, `loop`, `for x in a..b`, `for x in a..=b`, `for x in array`,
  `break`, `continue`
- **Structs** — declarations, literals, field access and assignment,
  `mut` parameters passed by reference (`apply(mut vault, ...)`)
- **Enums and match** — payload variants, `.Variant(x)` construction with
  type inference, `match` as statement and expression, literal patterns,
  `1 | 2 | 3` alternatives, bindings, `_` wildcard
- **Generics** — generic functions, structs and enums with type inference
  and monomorphization; built-in `Option<T>` and `Result<T, E>`
- **Methods** — `impl` blocks with `self` / `mut self`, including generic
  methods
- **Closures** — capture surrounding variables (mutable captures write
  through), function types `fn(i64) -> i64`
- **Arrays** — literals, `[T]` slice parameters, indexing, element
  assignment, slicing (`xs[1..4]`, `xs[2..]`, `xs[..3]`), `.len()`,
  iteration, `push` / `pop` / `contains` / `sort` / `reverse` / `map` /
  `filter` / `fold` / `any` / `all` / `count` / `sum`
- **Strings** — literals, interpolation, concatenation with `+`, equality,
  `.len()`, byte indexing, `upper` / `lower` / `trim` / `contains` /
  `starts_with` / `ends_with` / `split` / `parse_i64` / `parse_f64`,
  `print` / `println` for strings, numbers and bools
- **Maps** — `Map<K, V>` with `Map.new()`, `set`, `get_or`, `has`,
  `remove`, `keys`, `values`, `len`
- **Standard library** — `sqrt`, `pow`, `abs`, `min`, `max`, `floor`,
  `ceil`, `random_i64`, `read_file`, `write_file`, `input`, `args`, `env`,
  `exit`, `panic`, `to_str`
- **Modules** — `import "mathlib.blood"` merges files relative to the
  importing file, with cycle protection
- **Tests** — `test "name" { assert ... }` blocks, run with `--test`
- **Diagnostics** — errors carry `file:line:column`, the offending source
  line, and a caret pointing at the problem

</details>

---

## 🗺️ Examples tour

| File | What's inside |
| --- | --- |
| 👋 [`examples/hello.blood`](examples/hello.blood) | Hello world |
| 🐚 [`examples/fibonacci.blood`](examples/fibonacci.blood) | Recursion + tests |
| 🥤 [`examples/fizzbuzz.blood`](examples/fizzbuzz.blood) | Refinement types + `needs` |
| 🧺 [`examples/arrays.blood`](examples/arrays.blood) | Arrays, slices, iteration |
| 🔐 [`examples/vault.blood`](examples/vault.blood) | Structs, enums, `match`, `mut` |
| 🧬 [`examples/generics.blood`](examples/generics.blood) | Generics + `impl` methods |
| 📚 [`examples/stdlib.blood`](examples/stdlib.blood) | `Result` propagation + stdlib |
| 🎪 [`examples/showcase.blood`](examples/showcase.blood) | Maps, closures, interpolation |
| 🧩 [`examples/modules/`](examples/modules/) | Multi-file imports |

---

## 🏭 How it works

```mermaid
flowchart LR
    A["🩸 .blood source"] --> B["🔤 lexer.py<br/>tokens with positions"]
    B --> C["🌳 parser.py<br/>recursive-descent parser → AST"]
    C --> D["🔍 codegen.py<br/>type checking + C99 codegen"]
    D --> E["🏭 compiler.py<br/>cc / gcc / clang"]
    E --> F["⚡ native executable"]
    D --> G["🌐 clang --target=wasm32"]
    G --> H["🕸️ WebAssembly module"]
```

---

## 🧪 Development

```sh
python3 -m unittest discover -s tests -v
```

39 tests cover the lexer, parser, code generation (by compiling and running
programs), WebAssembly output, and error diagnostics. Requires Python 3.10+
and a C compiler. CI runs everything on every push 🤖✅

---

## 🛣️ Roadmap / not yet supported

The full standard library (UI 🖼️, HTTP 🌍, SQL 🗄️, …), effect checking for
`needs`/`fails`, ownership/borrow checking, model checking, property-based
testing, and incremental compilation. In WebAssembly, file and stdin access
are stubbed out.

---

<div align="center">

<img src="assets/logo.webp" width="120" alt="bloodc mascot">

### Made with 🩸, ☕ and a lot of ❤️

**MIT License** 📜 — do whatever you want, just be nice 🌸

⭐ Star it if the little blood drop made you smile ⭐

</div>
