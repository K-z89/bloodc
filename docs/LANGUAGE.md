# 🩸 The Blood Core Language — Reference

The language implemented by **bloodc 0.4.0** ✨ — a well-defined core
subset of [Blood](https://github.com/K-z89/bloodc), compiled to a native
executable ⚡ (through C99) or a WebAssembly module 🌐.

> 💡 New in **v0.4.0** is marked with 🆕 throughout. See
> [`../CHANGELOG.md`](../CHANGELOG.md) for the full history and
> [`../examples/showcase2.blood`](../examples/showcase2.blood) 🎪 for a
> runnable tour of the new features.

## 📑 Contents

- [🚀 Programs & commands](#-programs--commands)
- [🔤 Lexical basics](#-lexical-basics)
- [🧮 Types](#-types)
- [📦 Variables & constants](#-variables--constants)
- [🛠️ Functions](#️-functions)
- [🔁 Control flow](#-control-flow)
- [🎭 Structs, enums & match](#-structs-enums--match)
- [🧬 Generics & impl methods](#-generics--impl-methods)
- [🪄 Closures](#-closures)
- [❓ Option & Result](#-option--result)
- [🍰 Tuples](#-tuples)
- [🧺 Arrays](#-arrays)
- [💬 Strings](#-strings)
- [🗺️ Maps](#️-maps)
- [📚 Standard library](#-standard-library)
- [🧩 Modules](#-modules)
- [🧪 Tests](#-tests)
- [💬 REPL](#-repl)
- [🔍 Diagnostics](#-diagnostics)
- [🛣️ Not yet supported](#️-not-yet-supported)

---

## 🚀 Programs & commands

A program is one or more `.blood` files. Execution starts at
`pub fn main()`:

```blood
pub fn main() {
    println("Hello from Blood!")
}
```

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

Requires Python 3.10+ 🐍 and a C compiler (`cc`/`gcc`/`clang`) for native
output. Install as a command with `pip install .` 📦

## 🔤 Lexical basics

- **Comments** — `// line comment`
- **Identifiers** — letters, digits, `_`; must not start with a digit
- **Integer literals** — `42`, with optional type suffix: `60u64`, `7i32`
- **Float literals** — `3.14`, `144.0`
- **Bool literals** — `true`, `false`
- **String literals** — `"hello"`, with escapes (`\"`, `\\`, `\n`, …)
  and interpolation (see [Strings](#-strings))
- **Statements** are separated by newlines or `;` — semicolons are
  optional in most positions
- **Blocks** — `{ ... }`; the last expression of a block/function is its
  value (implicit return)

## 🧮 Types

| Type | Meaning |
| --- | --- |
| `i8` `i16` `i32` `i64` | signed integers |
| `u8` `u16` `u32` `u64` | unsigned integers |
| `f32` `f64` | floating point |
| `bool` | `true` / `false` |
| `str` | string |
| `[T]` | array / slice of `T` |
| `(A, B)` | tuple |
| `Map<K, V>` | hash map |
| `Option<T>` | `.Some(value)` or `.None` |
| `Result<T, E>` | `.Ok(value)` or `.Err(error)` |
| `fn(A) -> B` | function / closure type |

- **Casts** — `x.to_i64()` (and siblings `.to_u64()`, `.to_f64()`, …)
  or `x as i64`.
- **Type aliases** — `type Score = i64`
- **Refinement types** — a base type plus a predicate; literals are
  checked at compile time:

  ```blood
  type Month = u8 where self >= 1 && self <= 12
  ```

- **Operators** — arithmetic `+ - * / %`, comparison
  `== != < <= > >=`, logic `&& || !`, compound assignment
  `+= -= *= /=`, ranges `a..b` / `a..=b`. Constant expressions like
  `20 + 22` are folded at compile time ⚡

## 📦 Variables & constants

```blood
let name = "kian"          // immutable, type inferred
let mut count: i64 = 0     // mutable, annotated
count += 1
const LIMIT = 100          // compile-time constant
let (q, r) = (17 / 5, 17 % 5)   // 🍰 tuple destructuring
```

- Assigning to an immutable `let` is a compile error 🔍
- Scopes are shadowing-safe: an inner `let x` hides the outer `x`
  without disturbing it

## 🛠️ Functions

```blood
fn add(a: i64, b: i64) -> i64 {
    a + b                  // implicit return of the last expression
}

fn greet(name: str) {      // no `->` means no return value
    println("Salam {name}!")
    return                 // explicit early return also works
}

pub fn main() {
    println(add(20, 22))   // 42
}
```

- `pub fn` marks the entry point (`main`) and exported functions
- Recursion is supported 🌀
- **`mut` parameters** are passed by reference, so the callee can mutate
  the caller's value — pass them with `mut` at the call site too:

  ```blood
  fn bump(mut v: Vault) { v.balance += 1 }
  bump(mut vault)
  ```

- Effect clauses `needs { ... }` / `fails { ... }` are parsed (not yet
  enforced)

## 🔁 Control flow

### `if` / `else`

Statement and expression forms; `else if` chains work as expected:

```blood
let label = if score >= 90 { "A" } else { "B" }
```

### Loops

```blood
while n > 0 { n -= 1 }
loop { if done { break } }          // infinite loop
for i in 0..5 { println(i) }        // 0 1 2 3 4   (exclusive)
for i in 0..=5 { println(i) }       // 0 1 2 3 4 5 (inclusive)
for word in ["blood", "is", "fun"] { println(word) }
```

`break` exits a loop, `continue` skips to the next iteration.

### 🏷️ Labeled `break` / `continue` 🆕

Label a loop with `'name:` and target it from nested loops — no flag
variables needed:

```blood
let mut total = 0
'outer: for i in 0..5 {
    for j in 0..5 {
        if j == 2 { continue 'outer }   // next i, skip rest of inner
        if i == 3 { break 'outer }      // leave both loops
        total += 1
    }
}
println(total)   // 6
```

Labels work on `for`, `while`, and `loop`.

### 🍰 `for` destructuring 🆕

Iterating over tuples unpacks each element right in the loop header:

```blood
let pairs = [(1, "one"), (2, "two"), (3, "three")]
for (n, word) in pairs {
    println(to_str(n) + "=" + word)   // 1=one, 2=two, 3=three
}
```

## 🎭 Structs, enums & match

### Structs

```blood
struct Vault {
    balance: u64,
    locked: bool,
}

let mut vault = Vault { balance: 0u64, locked: false }
vault.balance += 100
println(vault.balance)
```

### Enums

Variants may carry a payload. Construct them with `.Variant(value)`;
the enum type is inferred from context:

```blood
enum Action {
    Deposit(u64),
    Withdraw(u64),
    Lock,
}

let action: Action = .Deposit(100u64)
```

### `match`

As a statement or an expression. Arms are tried top to bottom:

```blood
match action {
    .Deposit(n) => { vault.balance += n }
    .Withdraw(n) => { vault.balance -= n }
    .Lock => { vault.locked = true }
}

let size = match n {
    0 => "zero",
    1 | 2 | 3 => "small",     // alternatives
    _ => "big",               // wildcard
}
```

Patterns: literals, `a | b | c` alternatives, bindings (`n`),
`_` wildcard, and enum variants (`.Some(x)`).

#### 🎯 Range patterns 🆕

Match a whole range of numbers in one arm — `..=` is inclusive,
`..` is exclusive at the top:

```blood
let label: str = match score {
    90..=100 => "A",
    80..90 => "B",
    70..80 => "C",
    _ => "F",
}
```

#### 🛡️ Match guards 🆕

Add `if <condition>` after a pattern; the arm only fires when the
guard is true, and the guard can use the pattern's bindings:

```blood
let label: str = match score {
    90..=100 => "A",
    x if x >= 60 => "D",   // binds x, then checks it
    _ => "F",
}
```


## 🧬 Generics & impl methods

Generic functions, structs, and enums, with type inference and
monomorphization (each used instantiation gets its own specialized
code):

```blood
struct Box<T> {
    value: T,
}

fn identity<T>(x: T) -> T { x }

let answer = Box { value: 41 }        // Box<i64> inferred
println(identity("generics work"))
```

Methods live in `impl` blocks. `self` is read-only, `mut self` may
mutate; methods can be generic too:

```blood
impl Box {
    fn get(self) -> T {
        self.value
    }

    fn map<U>(self, f: fn(T) -> U) -> Box<U> {
        Box { value: f(self.value) }
    }
}

println(answer.map(|x: i64| x + 1).get())   // 42
```

## 🪄 Closures

Anonymous functions capture surrounding variables; mutable captures
write through to the original:

```blood
let factor = 3
let triple = |x: i64| x * factor
println(triple(14))                    // 42

let mut total = 0
let accumulate = |x: i64| { total += x }
for n in [10, 20, 12] { accumulate(n) }
println(total)                         // 42
```

Closures can annotate a return type and use a block body — handy when
the result type must be spelled out (e.g. for `and_then`):

```blood
|x: i64| -> i64 { x * 2 }
```

## ❓ Option & Result

`Option<T>` is `.Some(value)` or `.None`; `Result<T, E>` is
`.Ok(value)` or `.Err(error)`. Match on them, propagate errors with
`?`, or chain combinators 🆕:

```blood
fn parse_positive(s: str) -> Result<i64, str> {
    let n = s.parse_i64()
    if n > 0 { .Ok(n) } else { .Err("not positive") }
}

fn double_it(s: str) -> Result<i64, str> {
    let n = parse_positive(s)?    // `?` returns the Err early
    .Ok(n * 2)
}
```

`?` is supported in `let`, assignment, and return positions.

### Combinators 🆕

| Method | On | Meaning |
| --- | --- | --- |
| `map(f)` | `Option` / `Result` | transform the wrapped value |
| `and_then(f)` | `Option` / `Result` | chain a function returning `Option` / `Result` |
| `unwrap_or(default)` | `Option` / `Result` | value, or `default` if `.None` / `.Err` |
| `unwrap()` | `Option` / `Result` | value; panics on `.None` / `.Err` |
| `expect(msg)` | `Option` / `Result` | like `unwrap`, panics with `msg` |
| `is_some()` / `is_none()` | `Option` | predicates |
| `is_ok()` / `is_err()` | `Result` | predicates |

```blood
let some: Option<i64> = .Some(21)
let none: Option<i64> = .None
println(some.map(|x: i64| -> i64 { x * 2 }).unwrap_or(0))   // 42
println(none.unwrap_or(-1))                                  // -1
println(some.is_some())                                      // true
println(none.is_none())                                      // true

let ok: Result<i64, str> = .Ok(7)
println(ok.and_then(|x: i64| -> Result<i64, str> { .Ok(x + 1) }).unwrap())  // 8
println(ok.is_ok())                                          // true
```

## 🍰 Tuples

```blood
let pair = (7, "seven")
println(pair.0)                 // 7
println(pair.1)                 // seven
let (q, r) = (17 / 5, 17 % 5)   // destructuring in let
for (n, word) in [(1, "one")] { println(word) }   // 🆕 in for
```

## 🧺 Arrays

```blood
let numbers = [5, 3, 8, 1, 9, 2]
println(numbers[0])        // indexing
println(numbers.len())
let slice = numbers[1..4]  // slicing: xs[1..4], xs[2..], xs[..3]
let mut words = ["blood", "rust"]
words.push("go")           // grow a mutable array
words[0] = "zig"           // element assignment
for n in numbers { println(n) }
```

Parameters can take slices: `fn first<T>(values: [T]) -> Option<T>`.

### Methods

| Method | Meaning |
| --- | --- |
| `len()` | number of elements |
| `push(x)` / `pop()` | append / remove-and-return last |
| `contains(x)` | membership test |
| `sort()` / `reverse()` | in-place ordering |
| `map(f)` / `filter(f)` | transform / keep matching |
| `fold(init, f)` | reduce to one value |
| `any(f)` / `all(f)` / `count(f)` | predicates |
| `sum()` | total of a numeric array |
| `join(sep)` 🆕 | join a string array: `["blood", "is", "fun"].join(" ")` → `"blood is fun"` |
| `first()` / `last()` 🆕 | first / last element |
| `min()` / `max()` 🆕 | smallest / largest element |
| `take(n)` 🆕 | first `n` elements as a new array |
| `drop(n)` 🆕 | all but the first `n` elements |
| `reversed()` 🆕 | reversed copy (original untouched) |
| `is_empty()` 🆕 | `len() == 0` |

```blood
let nums = [5, 2, 8, 1, 9]
println(nums.min())              // 1
println(nums.max())              // 9
println(nums.first())            // 5
println(nums.last())             // 9
println(nums.reversed().first()) // 9
println(nums.take(2).sum())      // 7
println(nums.drop(3).len())      // 2
println(nums.is_empty())         // false
```

Chaining works throughout:

```blood
let total = numbers
    .map(|x: i64| x * 2)
    .filter(|x: i64| x > 8)
    .fold(0, |acc: i64, x: i64| acc + x)
```

## 💬 Strings

```blood
let name = "kian"
println("Salam {name}!")            // interpolation
println("scores: {scores.len()}")   // any expression inside { }
println("blood" + "c")              // concatenation with +
println(name == "kian")             // equality
println(name.len())
println(name[0])                    // byte indexing
```

### Methods

| Method | Meaning |
| --- | --- |
| `len()` | length |
| `upper()` / `lower()` / `trim()` | case & whitespace |
| `contains(sub)` / `starts_with(p)` / `ends_with(s)` | tests |
| `split(sep)` | split into an array of strings |
| `parse_i64()` / `parse_f64()` | parse numbers |
| `repeat(n)` 🆕 | `"ha".repeat(3)` → `"hahaha"` |
| `pad_left(width, pad)` 🆕 | `"7".pad_left(3, "0")` → `"007"` (pad optional) |
| `pad_right(width, pad)` 🆕 | `"7".pad_right(3, ".")` → `"7.."` (pad optional) |
| `lines()` 🆕 | split into lines: `"a\nb".lines().len()` → `2` |
| `index_of(sub)` 🆕 | position of `sub`: `"hello".index_of("ll")` → `2` |
| `is_empty()` 🆕 | `len() == 0` |

`print` / `println` accept strings, numbers, and bools.

## 🗺️ Maps

```blood
let mut scores: Map<str, i64> = Map.new()
for name in ["kian", "sara", "reza", "kian", "sara", "kian"] {
    scores.set(name, scores.get_or(name, 0) + 1)
}
for name in scores.keys() {
    println("{name}: {scores.get_or(name, 0)}")
}
```

| Method | Meaning |
| --- | --- |
| `Map.new()` | create an empty map (annotate the type) |
| `set(k, v)` | insert / update |
| `get_or(k, default)` | value for `k`, or `default` |
| `has(k)` | key present? |
| `remove(k)` | delete a key |
| `keys()` / `values()` | arrays of keys / values |
| `len()` | number of entries |

## 📚 Standard library

Free functions, available everywhere — no import needed:

### Output & input

| Function | Meaning |
| --- | --- |
| `print(x)` / `println(x)` | write a string, number, or bool (`println` adds `\n`) |
| `input()` | read a line from stdin |
| `args()` | command-line arguments as an array |
| `env(name)` | environment variable |
| `to_str(x)` | convert a value to `str` |
| `exit(code)` / `panic(msg)` | stop the program |

### Math

| Function | Meaning |
| --- | --- |
| `sqrt(x)` / `pow(x, y)` | roots & powers |
| `abs(x)` / `min(a, b)` / `max(a, b)` | basics |
| `floor(x)` / `ceil(x)` | rounding |
| `random_i64(lo, hi)` | random integer in range |
| `gcd(a, b)` 🆕 | greatest common divisor: `gcd(48, 36)` → `12` |
| `clamp(x, lo, hi)` 🆕 | keep `x` inside `[lo, hi]`: `clamp(150, 0, 100)` → `100` |
| `sign(x)` 🆕 | `-1`, `0`, or `1`: `sign(-5)` → `-1` |

### Files

| Function | Meaning |
| --- | --- |
| `read_file(path)` | whole file as a string |
| `write_file(path, contents)` | write a string to a file |

> 🌐 In WebAssembly, file and stdin access are stubbed out.

### Encoding, hashing & paths 🆕

| Function | Meaning |
| --- | --- |
| `base64_encode(s)` | `base64_encode("blood")` → `"Ymxvb2Q="` |
| `base64_decode(s)` | `base64_decode("Ymxvb2Q=")` → `"blood"` |
| `json_escape(s)` | quoted, escaped JSON string: `json_escape("a\"b")` → `"\"a\\\"b\""` |
| `hash_str(s)` | stable string hash as `i64` (equal strings hash equal) |
| `path_basename(p)` | `path_basename("/home/kian/main.blood")` → `"main.blood"` |
| `path_dirname(p)` | `path_dirname("/home/kian/main.blood")` → `"/home/kian"` |
| `path_extension(p)` | `path_extension("/home/kian/main.blood")` → `"blood"` |

## 🧩 Modules

`import` merges another file, resolved relative to the importing file,
with cycle protection:

```blood
import "mathlib.blood"

pub fn main() {
    println(add(20, 22))   // defined in mathlib.blood
}
```

See [`../examples/modules/`](../examples/modules/) 🧩

## 🧪 Tests

Test blocks live next to the code and run with `--test`:

```blood
test "locked vault keeps its balance" {
    let mut vault = Vault { balance: 10u64, locked: true }
    apply(mut vault, .Withdraw(10u64))
    assert vault.balance == 10u64
}
```

```sh
bloodc examples/vault.blood --test
```

## 💬 REPL

```sh
bloodc repl
```

Type expressions and declarations interactively; declarations persist
for the session. Meta-commands 🆕:

| Command | What it does |
| --- | --- |
| `:help` 🆕 | list the REPL commands |
| `:clear` 🆕 | reset the session (forget all declarations) |
| `:decls` 🆕 | show the declarations made so far |
| `exit` | leave the REPL |

## 🔍 Diagnostics

Errors carry `file:line:column`, the offending source line, and a caret
pointing at the problem 👉

Mistyped names get a did-you-mean suggestion 🆕:

```text
error: unknown variable 'cuont'; did you mean 'count'?
```

The formatter (`--fmt`) is string-brace aware 🆕 — braces inside string
literals don't affect indentation:

```blood
pub fn main() {
    println("}")   // formats just fine 💅
    println(1)
}
```

## 🛣️ Not yet supported

The full Blood standard library (UI 🖼️, HTTP 🌍, SQL 🗄️, …), effect
checking for `needs`/`fails`, ownership/borrow checking, model
checking, property-based testing, and incremental compilation.
`bloodc` is an independent, unofficial project and is not affiliated
with Anomaly.

---

<div align="center">

### Made with 🩸, ☕ and a lot of ❤️

[⬅️ Back to the README](../README.md) · [📜 Changelog](../CHANGELOG.md)

</div>
