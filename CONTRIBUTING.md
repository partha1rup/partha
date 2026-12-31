# Contributing to Partha

1. Install Python 3.11+, Clang 17+, and Node.js 18+.
2. Run `python3 -m unittest discover -s tests -v` before and after changes.
3. Add a test for every parser, semantic, optimizer, codegen, runtime, or web change.
4. Keep Easy Mode deterministic: add explicit sentence patterns, never guess user intent.
5. Preserve source spans on new AST nodes so diagnostics stay precise.
6. Update `docs/LANGUAGE.md` and `docs/ARCHITECTURE.md` with user-visible changes.
