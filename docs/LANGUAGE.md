# 🩸 The Blood core subset

bloodc compiles a core subset of Blood. Highlights:

- `fn` / `pub fn`, recursion, implicit return, `needs`/`fails` clauses
  (parsed, not yet enforced)
- Integers `i8`–`i64` / `u8`–`u64`, `f32`/`f64`, `bool`, `str`
- Refinement types: `type Month = u8 where self >= 1 && self <= 12`
- Structs, enums with payloads, `match`, `mut` parameters
- Generics with inference and monomorphization, `impl` methods
- Capturing closures, `Option`/`Result` with `?`
- Arrays, slices, tuples, `Map<K, V>`, string interpolation
- Multi-file `import`, built-in `test` blocks
- Native output via C99, WebAssembly via clang

Not yet supported: the full standard library (UI/HTTP/SQL), effect
checking, ownership/borrow checking, model checking, property tests.
