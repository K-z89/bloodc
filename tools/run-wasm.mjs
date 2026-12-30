// Run a bloodc WebAssembly module: node tools/run-wasm.mjs program.wasm
import { readFile } from "node:fs/promises";

const path = process.argv[2];
if (!path) {
  console.error("usage: node tools/run-wasm.mjs program.wasm");
  process.exit(1);
}
const bytes = await readFile(path);
let memory;
const decoder = new TextDecoder();
const { instance } = await WebAssembly.instantiate(bytes, {
  env: {
    blood_write(ptr, len) {
      const text = decoder.decode(new Uint8Array(memory.buffer, ptr, len));
      process.stdout.write(text);
    },
  },
});
memory = instance.exports.memory;
instance.exports.main(0, 0);
