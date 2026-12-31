// Browser / Node host for Partha WebAssembly programs.
// Usage in Node: node runtime/partha_host.js dist/app.wasm
// In a browser, import createParthaImports and pass your own output/input.

export function createParthaImports(getMemory, options = {}) {
  const write = options.write || ((text) => console.log(text));
  const promptUser = options.prompt || ((text) => {
    if (typeof window !== "undefined" && window.prompt) return window.prompt(text) || "";
    return "";
  });

  function readString(ptr) {
    const bytes = new Uint8Array(getMemory().buffer);
    let end = ptr;
    while (bytes[end] !== 0) end++;
    return new TextDecoder().decode(bytes.slice(ptr, end));
  }

  // The generated WASM module exports partha_alloc, a bump allocator over a
  // static heap. Host functions that create strings use it through the
  // allocator callback supplied after instantiation when available.
  let allocator = options.alloc || null;

  function writeString(text) {
    if (!allocator) throw new Error("Partha host allocator is not connected yet");
    const encoded = new TextEncoder().encode(text);
    const ptr = Number(allocator(BigInt(encoded.length + 1)));
    const bytes = new Uint8Array(getMemory().buffer);
    bytes.set(encoded, ptr);
    bytes[ptr + encoded.length] = 0;
    return ptr;
  }

  const imports = {
    env: {
      partha_print_int: (value) => write(String(value)),
      partha_print_float: (value) => write(String(value)),
      partha_print_bool: (value) => write(value ? "true" : "false"),
      partha_print_string: (ptr) => write(readString(ptr)),
      partha_write_int: (value) => write(String(value)),
      partha_write_float: (value) => write(String(value)),
      partha_write_bool: (value) => write(value ? "true" : "false"),
      partha_write_string: (ptr) => write(readString(ptr)),
      partha_string_compare: (a, b) => {
        const left = readString(a), right = readString(b);
        return left < right ? -1n : left > right ? 1n : 0n;
      },
      partha_str_concat: (a, b) => writeString(readString(a) + readString(b)),
      partha_int_to_string: (value) => writeString(String(value)),
      partha_float_to_string: (value) => writeString(String(value)),
      partha_bool_to_string: (value) => writeString(value ? "true" : "false"),
      partha_string_length: (ptr) => BigInt(readString(ptr).length),
      partha_string_to_int: (ptr) => BigInt(parseInt(readString(ptr), 10) || 0),
      partha_string_to_float: (ptr) => parseFloat(readString(ptr)) || 0,
      partha_input_string: (ptr) => writeString(promptUser(readString(ptr))),
      partha_input_int: (ptr) => BigInt(parseInt(promptUser(readString(ptr)), 10) || 0),
      partha_input_float: (ptr) => parseFloat(promptUser(readString(ptr))) || 0,
      partha_input_bool: (ptr) => {
        const value = promptUser(readString(ptr)).trim().toLowerCase();
        return ["true", "sach", "haan", "1"].includes(value) ? 1 : 0;
      },
      partha_panic_out_of_memory: () => { throw new Error("Partha runtime error: out of memory"); },
      partha_panic_divide_by_zero: () => { throw new Error("Partha runtime error: division by zero"); },
      partha_panic_index: (index, length) => {
        throw new Error(`Partha runtime error: list index ${index} is outside 0..${length - 1n}`);
      },
    },
  };

  return {
    imports,
    connect(instance) {
      allocator = instance.exports.partha_alloc;
    },
  };
}

export async function runParthaWasm(bytes, options = {}) {
  let memory = null;
  const host = createParthaImports(() => memory, options);
  const { instance } = await WebAssembly.instantiate(bytes, host.imports);
  memory = instance.exports.memory;
  host.connect(instance);
  return instance.exports.main();
}

const isNodeMain = typeof process !== "undefined" && process.argv?.[1]?.endsWith("partha_host.js");
if (isNodeMain) {
  const fs = await import("node:fs/promises");
  const file = process.argv[2];
  if (!file) {
    console.error("Usage: node runtime/partha_host.js <app.wasm>");
    process.exit(2);
  }
  const bytes = await fs.readFile(file);
  const code = await runParthaWasm(bytes);
  process.exit(Number(code || 0));
}
