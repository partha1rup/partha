# Partha Compiler Architecture

## Pipeline

```text
.partha source
    |
    v
Lexer (indentation, URLs, strings, source spans)
    |
    v
Parser (Easy Mode + core Partha -> AST)
    |
    v
Semantic analyzer (scopes, symbols, static types, safety checks)
    |
    v
AST optimizer (folding, propagation, simplification, dead code)
    |
    v
LLVM IR generator (typed AST -> LLVM IR)
    |
    +----------------------+-----------------------+
    |                      |                       |
    v                      v                       v
Native binary        WebAssembly              Web app
Clang + runtime.c    wasm32 + host imports    HTML/CSS/JS + app.wasm
```

## Lexer

`partha_compiler/lexer.py` is indentation-aware. It emits `INDENT` and
`DEDENT` tokens, preserves source spans for diagnostics, understands string
escapes, and tokenizes complete URLs so `https://` is never mistaken for a
comment or operators.

## Parser and AST

`partha_compiler/parser.py` uses recursive descent for declarations and
statements and a Pratt-style precedence chain for expressions. Easy Mode
sentence patterns and core Partha syntax produce the same AST nodes defined in
`partha_compiler/ast_nodes.py`.

Examples:

- `bolo "Hello"` and `print("Hello")` both become `Print`.
- `link banao "Channel"` with a `jaye` line becomes a typed `Link` node.
- `agar umar 18 ya zyada hai` becomes a `Binary(">=", umar, 18)` condition.
- `skills mein ye rakho` becomes a `VarDecl` containing a `ListLiteral`.

## Semantic analyzer

`partha_compiler/semantic.py` performs:

- function and struct registration
- lexical scope and symbol resolution
- static type inference and checking
- int-to-float promotion where safe
- constant mutation checks
- function arity and argument checks
- return type and return-path checks
- loop context checks for `break` and `continue`
- homogeneous list checks
- struct field and constructor checks
- safe link scheme validation
- annotation of expressions with resolved types and symbol IDs

The code generator consumes only semantically checked, typed AST nodes.

## AST optimization passes

`partha_compiler/optimizer.py` runs before LLVM generation:

1. Constant folding for arithmetic, comparisons, logic, strings, and selected
   built-ins.
2. Constant propagation for `const` values.
3. Algebraic simplification such as `x + 0`, `x * 1`, and pure `x * 0`.
4. Short-circuit simplification that preserves call semantics.
5. Dead-branch elimination for constant conditions.
6. Removal of `while false`, non-positive constant repeats, unreachable code,
   and pure expression statements.

Division by zero is deliberately not folded away; it remains a clear runtime
diagnostic.

## LLVM IR generation

`partha_compiler/codegen_llvm.py` emits LLVM IR directly:

- `int` -> `i64`
- `float` -> `double`
- `bool` -> `i1`
- `string` -> opaque `ptr`
- `list[T]` -> `{ ptr, i64 }`
- structs -> named LLVM struct types
- locals -> entry-block `alloca` slots, ideal for LLVM `mem2reg`
- conditions and loops -> explicit basic blocks
- `and`/`or` -> short-circuit blocks with `phi` nodes
- list indexing -> bounds check, panic block, and typed `getelementptr`
- division/remainder -> zero check and panic block
- string concatenation and conversion -> runtime calls
- C externs -> LLVM declarations with the original symbol name

The generated module includes a small bump allocator used for list storage on
both native and WebAssembly targets. Native programs link
`runtime/partha_runtime.c`; WebAssembly programs import the same runtime symbol
names from the JavaScript host.

## LLVM optimization and linking

The driver in `partha_compiler/compiler.py` invokes Clang/LLVM:

Native:

```bash
clang -O2 program.ll runtime/partha_runtime.c -lm -o app
```

WebAssembly:

```bash
clang --target=wasm32-unknown-unknown -nostdlib -O2 \
  -Wl,--no-entry -Wl,--export=main -Wl,--export=partha_alloc \
  -Wl,--export-memory -Wl,--allow-undefined \
  program.ll -o app.wasm
```

`--emit-llvm` writes the Partha-generated IR. `--emit-optimized-llvm` asks
LLVM to write IR after its optimization pipeline. Optimization levels are
`-O0`, `-O1`, `-O2`, `-O3`, `-Os`, and `-Oz`.

## Web backend

`partha_compiler/web.py` converts page, heading, text, link, and button AST
nodes into semantic HTML and scoped CSS. Button actions become JavaScript
handlers, dynamic headings refresh after actions, and the same program is
compiled to `app.wasm`. Console output from the WASM module is displayed in the
page output area through `partha_host.js`.

## Diagnostics

Compiler errors carry a span and render as:

```text
app.partha:3:14: error: cannot store string in 'age' of type int
  age: int = "twenty"
             ^
```

## Testing strategy

The test suite covers lexer indentation, Easy Mode AST shapes, semantic errors,
native execution, recursion, lists, input, short-circuit behavior, optimizer
output, runtime panics, structs, C externs, WebAssembly execution through Node,
and web app generation.
