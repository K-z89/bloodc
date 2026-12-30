# bloodc 🩸

A compiler for the **Blood core language**, written in Python. It compiles
Blood source to C99 and then to a native executable with your system C
compiler (`cc`/`gcc`/`clang`).

> **Scope, honestly:** Blood (by Anomaly, the OpenCode team) is an early
> pre-alpha language with a huge surface — typed effects, model checking,
> property tests, SIMD, a native UI library, and a 3.6M-line codebase.
> Reimplementing all of that is not a weekend project. `bloodc` implements a
> complete compiler pipeline — lexer, parser, semantic/type checking, and
> native code generation — for a well-defined **core subset** of the language:
> the parts you need to write real programs in Blood syntax today. It is an
> independent, unofficial project and is not affiliated with Anomaly.

## Quick start

```sh
git clone https://github.com/K-z89/bloodc
cd bloodc
python3 -m bloodc examples/hello.blood -o hello
./hello
```

Or install it as a command:

```sh
pip install .
bloodc examples/fibonacci.blood -o fib && ./fib
bloodc examples/vault.blood --test     # run the file's test blocks
bloodc examples/arrays.blood --check    # type-check only
bloodc examples/hello.blood --emit-c hello.c -o hello
bloodc examples/modules/main.blood -o app && ./app   # multi-file imports
bloodc examples/showcase.blood --target wasm -o showcase.wasm
node tools/run-wasm.mjs showcase.wasm                 # run in WebAssembly
bloodc repl                                           # interactive REPL
bloodc examples/hello.blood --fmt                     # format in place
bloodc examples/hello.blood --emit-ast                # AST as JSON
```

## Example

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
    println(vault.balance)   // 100
}

test "locked vault keeps its balance" {
    let mut vault = Vault { balance: 10u64, locked: true }
    apply(mut vault, .Withdraw(10u64))
    assert vault.balance == 10u64
}
```

More examples live in [`examples/`](examples/): hello world, Fibonacci,
FizzBuzz with refinement types, arrays and slices, generics with `impl`
methods, the standard library with `Result` propagation, multi-file modules
under `examples/modules/`, and the vault above.

## Supported language

- **Functions** — `fn` / `pub fn`, recursion, implicit return of the last
  expression, explicit `return`, `needs { ... }` / `fails { ... }` effect
  clauses (parsed; not yet enforced)
- **Types** — `i8`–`i64`, `u8`–`u64`, `f32`, `f64`, `bool`, `str`, numeric
  suffixes (`60u64`), casts with `.to_i64()` / `as`, type aliases, and
  refinement types (`type Month = u8 where self >= 1 && self <= 12`) with
  compile-time checking of literals
- **Variables** — `let`, `let mut`, type annotations, immutability checking,
  shadowing-safe scopes, `const` declarations
- **Control flow** — `if` / `else if` / `else` as statement and expression,
  `while`, `loop`, `for x in a..b`, `for x in a..=b`, `for x in array`,
  `break`, `continue`
- **Structs** — declarations, literals, field access and assignment,
  `mut` parameters passed by reference (`apply(mut vault, ...)`)
- **Enums and match** — payload variants, `.Variant(x)` construction with
  type inference, `match` as statement and expression, literal patterns,
  `1 | 2 | 3` alternatives, bindings, `_` wildcard
- **Arrays** — literals, `[T]` slice parameters, indexing, element
  assignment, slicing (`xs[1..4]`, `xs[2..]`, `xs[..3]`), `.len()`,
  iteration
- **Strings** — literals, concatenation with `+`, equality, `.len()`,
  byte indexing, `print` / `println` for strings, numbers and bools
- **Generics** — generic functions, structs and enums with type inference
  and monomorphization: `fn identity<T>(x: T) -> T`, `Box<T>`, `Option<T>`,
  `Result<T, E>`
- **Methods** — `impl` blocks with `self` / `mut self`, including generic
  methods like `box.map(|x: i64| x + 1)`
- **Closures** — `|x: i64| x * 2` with capture of surrounding variables
  (mutable captures write through), function types `fn(i64) -> i64`, and
  higher-order array operations `map` / `filter` / `fold` / `any` / `all` /
  `count` / `sum`
- **Hash maps** — `Map<str, i64>` with `Map.new()`, `set`, `get_or`, `has`,
  `remove`, `keys`, `values`, `len` (open addressing, grows automatically)
- **String interpolation** — `"Salam {name}, {age + 1}!"`, plus `to_str()`
- **Destructuring** — `let (quotient, remainder) = (17 / 5, 17 % 5)`
- **WebAssembly** — `--target wasm` (needs clang) produces a `.wasm` module
  with a tiny built-in runtime; run it with `tools/run-wasm.mjs` or any host
  that provides `env.blood_write`
- **Tooling** — interactive `bloodc repl`, `--fmt` formatter, `--emit-ast`
- **Error propagation** — `let n = parse_positive(s)?` unwraps `Result` /
  `Option` and returns the error early
- **Tuples** — `(i64, str)` types, `(1, "two")` literals, `pair.0` access
- **Standard library** — array `push` / `pop` / `contains` / `sort` /
  `reverse`; string `upper` / `lower` / `trim` / `contains` / `starts_with` /
  `ends_with` / `split` / `parse_i64` / `parse_f64`; `sqrt`, `pow`, `abs`,
  `min`, `max`, `floor`, `ceil`, `random_i64`, `read_file`, `write_file`,
  `input`, `args`, `env`, `exit`, `panic`
- **Modules** — `import "mathlib.blood"` merges files relative to the
  importing file, with cycle protection
- **Tests** — `test "name" { assert ... }` blocks, run with `--test`
- **Diagnostics** — errors carry `file:line:column`, the offending source
  line, and a caret pointing at the problem
- **Optimization** — constant folding at compile time, plus `-O2` from the
  system C compiler

## Not yet supported

The full standard library (UI, HTTP, SQL, …), effect checking for
`needs`/`fails`, ownership/borrow checking, model checking, property-based
testing, and incremental compilation. In WebAssembly, file and stdin access
are stubbed out.
These are the roadmap, roughly in that order.

## How it works

```
.blood source
   │  bloodc/lexer.py      tokens with positions
   ▼
   │  bloodc/parser.py     recursive-descent parser → AST
   ▼
   │  bloodc/codegen.py    type checking + C99 code generation
   ▼
   │  bloodc/compiler.py   invokes cc/gcc/clang
   ▼
native executable
```

## Development

```sh
python3 -m unittest discover -s tests -v
```

39 tests cover the lexer, parser, code generation (by compiling and running
programs), and error diagnostics. Requires Python 3.10+ and a C compiler.

## License

MIT
