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
FizzBuzz with refinement types, arrays and slices, and the vault above.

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
- **Tests** — `test "name" { assert ... }` blocks, run with `--test`
- **Diagnostics** — errors carry `file:line:column` and explain the problem
  (undefined names, type mismatches, immutable assignment, wrong arity,
  unknown fields, out-of-range refinement literals, …)

## Not yet supported

Generics, closures, the full standard library (UI, HTTP, SQL, …), effect
checking for `needs`/`fails`, ownership/borrow checking, model checking,
property-based testing, WebAssembly output, and incremental compilation.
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

24 tests cover the lexer, parser, code generation (by compiling and running
programs), and error diagnostics. Requires Python 3.10+ and a C compiler.

## License

MIT
