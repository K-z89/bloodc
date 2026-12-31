# 📜 Changelog

All notable changes to **bloodc** 🩸 — the tiny, cute & mighty compiler
for the Blood core language.

## [0.4.0] — 2026-12-31 🎉

47 tests passing ✅ · New example:
[`examples/showcase2.blood`](examples/showcase2.blood) 🎪 ·
Full reference: [`docs/LANGUAGE.md`](docs/LANGUAGE.md) 📖

### ✨ Added

- 🎯 **Match guards** — `x if x >= 60 => "D"`: an arm only fires when its
  guard expression is true.
- 🎯 **Range patterns** — `90..=100 => "A"` (inclusive) and
  `80..90 => "B"` (exclusive) directly in `match` arms.
- 🏷️ **Labeled `break` / `continue`** — label any loop with `'outer:` and
  jump out of (or restart) it from nested loops:
  `break 'outer`, `continue 'outer`. Works on `for`, `while`, and `loop`.
- 🍰 **`for` destructuring** — `for (n, word) in pairs { ... }` unpacks
  tuples while iterating.
- ❓ **`Option` / `Result` combinators** — `map`, `and_then`, `unwrap_or`,
  `unwrap`, `expect`, and the predicates `is_some` / `is_none` /
  `is_ok` / `is_err`, so chains like
  `some.map(|x: i64| -> i64 { x * 2 }).unwrap_or(0)` just work.
- 🔤 **String methods** — `repeat(n)`, `pad_left(width, pad)`,
  `pad_right(width, pad)`, `lines()`, `index_of(sub)`, `is_empty()`.
- 🧺 **Array methods** — `join(sep)` (for string arrays), `first()`,
  `last()`, `min()`, `max()`, `take(n)`, `drop(n)`, `reversed()`,
  `is_empty()`.
- 📚 **Standard library**
  - 🔐 `base64_encode(s)` / `base64_decode(s)`
  - 🧾 `json_escape(s)` — returns the quoted, escaped JSON string
  - #️⃣ `hash_str(s)` — stable string hash as `i64`
  - 🗂️ `path_basename(p)` / `path_dirname(p)` / `path_extension(p)`
  - 🧮 `gcd(a, b)`, `clamp(x, lo, hi)`, `sign(x)`

### 💅 Improved

- 🔍 **Did-you-mean diagnostics** — an unknown name now suggests the
  closest known one: `unknown variable 'cuont'; did you mean 'count'?`
- 💬 **REPL commands** — `:help` lists commands, `:clear` resets the
  session, `:decls` shows what you've declared so far.
- 💅 **Formatter** — `--fmt` is now string-brace aware: braces inside
  string literals (e.g. `println("}")`) no longer break indentation.

## [0.3.0] — 2026-12-30 🧬

39 tests passing ✅

- 🧬 **Generics** with type inference and monomorphization — generic
  functions, structs, and enums (`fn identity<T>(x: T) -> T`, `Box<T>`).
- 🛠️ **`impl` methods** with `self` / `mut self`, including generic
  methods.
- 🪄 **Capturing closures** — capture surrounding variables (mutable
  captures write through); function types like `fn(i64) -> i64`.
- ❓ **`Option<T>` / `Result<T, E>`** with the `?` propagation operator.
- 🍰 **Tuples & destructuring** — `let (q, r) = (17 / 5, 17 % 5)`,
  `pair.0` / `pair.1`.
- 🗺️ **`Map<K, V>`** hash maps — `Map.new()`, `set`, `get_or`, `has`,
  `remove`, `keys`, `values`, `len`.
- 💬 **String interpolation** — `"Salam {name}!"`.
- 📚 **Standard library** — files, math, strings, `args()`, `input()`,
  `env()`, `to_str()`, and friends.
- 🧩 **Multi-file modules** — `import "mathlib.blood"` with cycle
  protection.
- 🌐 **WebAssembly target** — `--target wasm`, runnable with
  `node tools/run-wasm.mjs`.
- 💬 **Interactive REPL** — `bloodc repl`.
- 🤖 **CI** on every push.

## [0.2.0] — 2026-12-30 🧺

- 🧺 Arrays & slices (`xs[1..4]`, `xs[2..]`, `xs[..3]`), array methods
  (`map` / `filter` / `fold` / `sort` / `push` / `pop` / …).
- 🧮 Refinement types with compile-time literal checking
  (`type Month = u8 where self >= 1 && self <= 12`).
- 🔤 Richer strings (`upper` / `lower` / `trim` / `split` / `parse_i64` /
  `parse_f64`, …), casts (`.to_i64()`, `as`), numeric suffixes (`60u64`).
- 🧪 Built-in `test "name" { assert ... }` blocks (`--test`), `--check`,
  `--fmt`, `--emit-c`, `--emit-ast`.
- 🔍 Friendly diagnostics with `file:line:column`, source line, and caret.
- ⚡ Constant folding.

## [0.1.0] — 2026-12-30 🩸

- 🌱 First release: lexer 🔤, recursive-descent parser 🌳, type checking
  🔍, and C99 code generation 🏭 for the Blood core subset.
- 📦 Structs, enums with payload variants, `match`, `mut` parameters
  passed by reference.
- 🔁 `if` / `else`, `while`, `loop`, `for x in a..b` / `a..=b`,
  `break`, `continue`, recursion, implicit return.
- ⚡ Native executables via `cc` / `gcc` / `clang` — no dependencies,
  just Python 3.10+.
