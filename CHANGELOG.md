# Changelog

## 1.1.0

- Partha everywhere: browser playground (no install, starts with
  `hello.partha`), Node CLI (`npx @parthadigitalskill/partha hello.partha`),
  and the full Python + LLVM compiler share the same `.partha` files.
- JavaScript Easy Mode engine (`js/partha.js`) for browsers and Node:
  printing, variables, conditions, repeat, lists, pages, links, buttons,
  cards, and WhatsApp forms.
- Form syntax: badge, analytics, steps, privacy text, field/choice/submit
  with validation, progress, Google Analytics events, and WhatsApp submit.
  `examples/hi.partha` rebuilds the Digital Platform Selection Form page.
- VS Code extension for `.partha` files, Windows/macOS/Linux install
  scripts, and a GitHub Pages workflow for the playground.

## 1.0.0

- Initial production core compiler.
- Easy Mode English, Roman Hindi, and Hinglish syntax.
- Lexer, parser, AST, semantic analyzer, and AST optimizer.
- LLVM IR generation for native and WebAssembly targets.
- Native runtime, Node/browser WASM host, and web app generation.
- CLI: new, check, build, run, serve, and fmt.
- Shell integration: typing a `.partha` filename executes it in Bash/Zsh; direct file and shebang execution supported.
