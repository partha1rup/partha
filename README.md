# Partha Compiler

Partha is an LLVM-based programming language with two syntax layers:

- **Partha Easy Mode** for simple English, Roman Hindi, and Hinglish.
- **Core Partha** for typed functions, structs, lists, and C interoperability.

Both layers compile through the same AST, semantic analyzer, optimizer, and
LLVM backend. Easy Mode is not an interpreter: friendly words disappear during
compilation, and the output is a native binary, WebAssembly module, or web app.

## Use Partha anywhere - like HTML and JavaScript

Every Partha program starts with the same first file: **`hello.partha`**.

```partha
bhasha hinglish

naam ko "Partha" yaad rakho
bolo "Hello doston, main {naam} hun"
```

The extension is always **`.partha`** - like `.html` and `.js`. A web build
never produces `index.html`; `partha build hi.partha --target web -o dist`
produces `dist/hi.partha`, and `partha serve dist` opens `hello.partha`
first. On Cloudflare Pages/Netlify the included `_headers` and middleware
serve every `.partha` URL as a rendered page while the file stays pure,
readable Partha code. The installable playground registers `.partha` files
so they open directly in the Partha app.

Anyone can use Partha in three ways:

1. **Browser, no install** - open `playground/playground.partha` in any
   browser, or the GitHub Pages playground after publishing this repository.
   Write code, press Run, see output and the website preview. It starts with
   `hello.partha`, always.
2. **Node / npx** - after publishing the npm package:

   ```bash
   npx @parthadigitalskill/partha hello.partha
   npx @parthadigitalskill/partha build hi.partha --target web -o dist
   ```

   From this repository without publishing: `node bin/partha.js examples/hello.partha`
3. **Full compiler (Python + LLVM)** - native binaries and WebAssembly:

   ```bash
   ./scripts/install.sh        # Linux/macOS
   .\scripts\install.ps1       # Windows
   partha examples/hello.partha
   ```

Editors: the VS Code extension in `editors/vscode/` makes every `.partha`
file open with highlighting and snippets automatically.

## Features

- Indentation-aware lexer with source spans and friendly diagnostics
- Recursive-descent and Pratt parser producing a typed AST
- Semantic analyzer with scopes, static type checking, constants, function
  signatures, struct validation, link safety checks, and return-path checks
- AST optimization passes: constant folding, constant propagation,
  algebraic simplification, dead-branch elimination, unreachable-code removal,
  and pure-expression removal
- LLVM IR generation for native and `wasm32` targets
- LLVM optimization through Clang at `-O0`, `-O1`, `-O2`, `-O3`, `-Os`, or `-Oz`
- Native runtime for printing, strings, input, lists, structs, and panics
- WebAssembly host for Node and browsers
- Web target generating semantic HTML, CSS, JavaScript button handlers,
  `app.wasm`, and the Partha host runtime
- CLI commands: `new`, `check`, `build`, `run`, `serve`, and `fmt`

## Requirements

- Python 3.11 or newer
- Clang 17 or newer with LLVM and the WebAssembly target
- Node.js 18 or newer only for running `.wasm` files from the command line

Check Clang:

```bash
clang --version
clang --print-targets | grep wasm32
```

If Clang has a versioned name, set:

```bash
export PARTHA_CLANG=clang-18
```

## Install from source

```bash
git clone <your-repository-url> partha-compiler
cd partha-compiler
python3 -m pip install .
partha --version
```

For development without installing:

```bash
python3 -m partha_compiler --help
```

## Shell integration: type the filename to run it

Install the shell hook once:

```bash
./scripts/install-shell-integration.sh
source ~/.bashrc
```

Then typing a `.partha` filename executes it with the Partha runtime:

```bash
cd examples
hello.partha
"my program.partha" arg1 arg2
./hello.partha
```

The installer adds `partha` to `~/.local/bin`, installs the Bash/Zsh
command-not-found hook, registers a desktop/MIME handler for `.partha`
files, and makes the examples executable with a Partha shebang.

## Quick start

Create `hello.partha`:

```partha
bhasha hinglish

naam ko "Partha" yaad rakho
bolo "Hello doston, main {naam} hun"
dikhao "Digital skills seekho asaan bhasha mein"
```

Run it natively:

```bash
partha run hello.partha
```

Build a native binary and inspect LLVM IR:

```bash
partha build hello.partha --target native -o hello \
  --emit-llvm hello.ll \
  --emit-optimized-llvm hello.opt.ll
./hello
```

Build and run WebAssembly:

```bash
partha build hello.partha --target wasm -o hello.wasm
node runtime/partha_host.js hello.wasm
```

Build a web app:

```bash
partha build examples/counter-web.partha --target web -o dist
partha serve dist --port 5173
```

Then open `http://localhost:5173`.

## Easy Mode examples

Printing:

```partha
bolo Hello doston
dikhao "Welcome to Partha"
say "Hello from English mode"
```

Links:

```partha
link banao "Mera YouTube Channel"
    jaye https://youtube.com/@parthadigitalskill
    naye tab mein khule
```

Decisions and loops:

```partha
umar ko 20 rakho

agar umar 18 ya zyada hai
    bolo "adult"
nahi to
    bolo "minor"

5 baar dohrao
    bolo "Seekho, practice karo, aage badho"
```

Lists:

```partha
skills mein ye rakho
    "Video Editing"
    "Canva"
    "AI Tools"

har skill ke liye
    bolo skill
```

## Core Partha examples

Functions and recursion:

```partha
fn factorial(n: int) -> int:
    if n <= 1:
        return 1
    return n * factorial(n - 1)

print(factorial(6))
```

Structs and C interoperability:

```partha
struct User:
    name: string
    age: int = 18

extern "C" fn puts(text: string) -> int

user = User("Partha", 25)
print(user.name)
puts("Hello from C")
```

## Project structure

```text
partha-compiler/
├── partha_compiler/
│   ├── lexer.py          # indentation-aware lexer
│   ├── parser.py         # Easy Mode + core Partha parser
│   ├── ast_nodes.py      # AST definitions
│   ├── semantic.py       # scopes and type checking
│   ├── optimizer.py      # AST optimization passes
│   ├── codegen_llvm.py   # LLVM IR generation
│   ├── compiler.py       # native/WASM/web driver
│   ├── web.py            # HTML/CSS/JS generation
│   ├── cli.py            # partha command
│   └── runtime/          # packaged native + WASM runtimes
├── runtime/              # source copies for direct Node use
├── examples/
├── tests/
└── docs/
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The test suite compiles and executes native programs, runs WebAssembly through
Node, generates a web app, and checks diagnostics and optimizer behavior.

## Language and architecture docs

- [Language guide](docs/LANGUAGE.md)
- [Compiler architecture](docs/ARCHITECTURE.md)

## Version 1.0 scope

Partha 1.0 is a production-ready core compiler for typed programs, Easy Mode,
native binaries, WebAssembly, and generated web apps. It intentionally keeps
the core small and safe: no raw pointers, no unsafe blocks, no shell execution,
and no dangerous link schemes. Larger systems features such as packages,
async executors, threads, classes with methods, and server routing belong in
later language editions so the 1.0 compiler remains deterministic and testable.

## License

MIT. See [LICENSE](LICENSE).
