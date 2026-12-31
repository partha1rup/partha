from __future__ import annotations

import argparse
import http.server
import socketserver
import subprocess
import sys
import tempfile
from pathlib import Path

from . import __version__
from .compiler import ast_to_json, compile_source, runtime_file
from .diagnostics import ParthaError
from .parser import Parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="partha",
        description="Partha language compiler: Easy Mode and core Partha to LLVM, native binaries, WebAssembly, and web apps.",
    )
    parser.add_argument("--version", action="version", version=f"partha {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="parse and type-check a Partha file")
    check.add_argument("file")
    check.add_argument("--dump-ast", action="store_true", help="print the AST as JSON")

    build = sub.add_parser("build", help="compile a Partha file")
    build.add_argument("file")
    build.add_argument("--target", choices=["native", "wasm", "web"], default="native")
    build.add_argument("-o", "--output", help="output binary, .wasm file, or web directory")
    build.add_argument("-O", "--opt-level", default="2", choices=["0", "1", "2", "3", "s", "z"])
    build.add_argument("--emit-llvm", help="also write unoptimized LLVM IR to this path")
    build.add_argument("--emit-optimized-llvm", help="also write LLVM-optimized IR to this path")
    build.add_argument("--no-ast-opt", action="store_true", help="disable Partha AST optimization passes")

    run = sub.add_parser("run", help="compile and run a native or WebAssembly program")
    run.add_argument("file")
    run.add_argument("--target", choices=["native", "wasm"], default="native")
    run.add_argument("-O", "--opt-level", default="2", choices=["0", "1", "2", "3", "s", "z"])
    run.add_argument("program_args", nargs=argparse.REMAINDER, help="arguments after -- for the Partha program")

    new = sub.add_parser("new", help="create a new Partha project")
    new.add_argument("name")

    serve = sub.add_parser("serve", help="serve a built web directory")
    serve.add_argument("directory", nargs="?", default="dist")
    serve.add_argument("--port", type=int, default=5173)

    fmt = sub.add_parser("fmt", help="normalize tabs, trailing spaces, and final newline")
    fmt.add_argument("file")
    fmt.add_argument("--check", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    # Direct execution and shebang support:
    #   partha hello.partha
    #   #!/usr/bin/env partha
    if argv and argv[0].lower().endswith(".partha"):
        argv = ["run", argv[0], "--", *argv[1:]]
    args = build_parser().parse_args(argv)
    try:
        if args.command == "new":
            return cmd_new(args.name)
        if args.command == "serve":
            return cmd_serve(Path(args.directory), args.port)
        if args.command == "fmt":
            return cmd_fmt(Path(args.file), args.check)

        path = Path(args.file)
        source = path.read_text(encoding="utf-8")

        if args.command == "check":
            result = compile_source(source, filename=path.name, check_only=True)
            if args.dump_ast:
                print(ast_to_json(result.program))
            else:
                print(f"{path}: OK")
            return 0

        if args.command == "build":
            output = Path(args.output) if args.output else None
            result = compile_source(
                source,
                filename=path.name,
                target=args.target,
                output=output,
                opt_level=args.opt_level,
                emit_llvm=Path(args.emit_llvm) if args.emit_llvm else None,
                emit_optimized_llvm=Path(args.emit_optimized_llvm) if args.emit_optimized_llvm else None,
                optimize_ast=not args.no_ast_opt,
            )
            print(f"Built {result.output} ({args.target}, -O{args.opt_level}, AST optimizations: {result.optimizer_changes})")
            if result.web_files:
                for file in result.web_files:
                    print(f"  {file}")
            return 0

        if args.command == "run":
            with tempfile.TemporaryDirectory(prefix="partha-run-") as temp:
                output = Path(temp) / ("app.wasm" if args.target == "wasm" else "app")
                compile_source(
                    source,
                    filename=path.name,
                    target=args.target,
                    output=output,
                    opt_level=args.opt_level,
                )
                if args.target == "native":
                    completed = subprocess.run([str(output)])
                    return completed.returncode
                host = runtime_file("partha_host.js")
                completed = subprocess.run(["node", str(host), str(output)])
                return completed.returncode
    except ParthaError as error:
        filename = getattr(args, "file", "<input>")
        source = None
        if hasattr(args, "file"):
            try:
                source = Path(args.file).read_text(encoding="utf-8")
            except OSError:
                pass
        print(error.format(str(filename), source), file=sys.stderr)
        return 1
    except FileNotFoundError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def cmd_new(name: str) -> int:
    root = Path(name)
    if root.exists():
        print(f"error: '{name}' already exists", file=sys.stderr)
        return 1
    (root / "src").mkdir(parents=True)
    (root / "partha.toml").write_text(
        f'[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2026"\n\n[dependencies]\n',
        encoding="utf-8",
    )
    (root / "src" / "main.partha").write_text(
        'bhasha hinglish\n\nbolo "Hello doston, main Partha hun"\n',
        encoding="utf-8",
    )
    (root / "README.md").write_text(
        f"# {name}\n\nRun with:\n\n```bash\npartha run src/main.partha\npartha build src/main.partha --target web -o dist\n```\n",
        encoding="utf-8",
    )
    print(f"Created Partha project {root}")
    return 0


def cmd_serve(directory: Path, port: int) -> int:
    if not directory.exists():
        print(f"error: directory '{directory}' does not exist", file=sys.stderr)
        return 1
    class ParthaHandler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {
            **http.server.SimpleHTTPRequestHandler.extensions_map,
            ".partha": "text/html; charset=utf-8",
        }

        def do_GET(self):
            if self.path in {"/", "/index.html"}:
                pages = sorted(directory.glob("*.partha"))
                if pages:
                    target = "hello.partha" if (directory / "hello.partha").exists() else pages[0].name
                    self.send_response(302)
                    self.send_header("Location", "/" + target)
                    self.end_headers()
                    return
            super().do_GET()

    handler = lambda *a, **kw: ParthaHandler(*a, directory=str(directory), **kw)
    with socketserver.TCPServer(("", port), handler) as server:
        print(f"Serving {directory} at http://localhost:{port}")
        server.serve_forever()
    return 0


def cmd_fmt(path: Path, check: bool) -> int:
    source = path.read_text(encoding="utf-8")
    # Validate before formatting so fmt never hides a syntax error.
    Parser(source).parse()
    lines = [line.expandtabs(4).rstrip() for line in source.replace("\r\n", "\n").split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    formatted = "\n".join(lines) + "\n"
    if check:
        if formatted != source:
            print(f"{path}: needs formatting")
            return 1
        print(f"{path}: formatted")
        return 0
    path.write_text(formatted, encoding="utf-8")
    print(f"Formatted {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
