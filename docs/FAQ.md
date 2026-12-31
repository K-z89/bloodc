# ❓ FAQ

**Is this the official Blood compiler?** No — an independent implementation of a core subset, for learning and experiments.

**How does native codegen work?** bloodc emits C99 and invokes `cc`/`gcc`/`clang`.

**WebAssembly?** `--target wasm` with a tiny runtime shim; run with `tools/run-wasm.mjs`.

**Why no borrow checker?** The subset focuses on language surface: generics, closures, Option/Result, Map, modules.
