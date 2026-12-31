from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .ast_nodes import Program
from .codegen_llvm import LLVMCodeGenerator
from .diagnostics import ParthaError
from .optimizer import Optimizer
from .parser import Parser
from .semantic import SemanticAnalyzer
from .web import generate_web


@dataclass
class CompileResult:
    program: Program
    llvm_ir: str
    output: Path | None
    llvm_path: Path | None = None
    optimized_llvm_path: Path | None = None
    web_files: list[Path] | None = None
    optimizer_changes: int = 0


def find_clang() -> str:
    configured = os.environ.get("PARTHA_CLANG")
    candidates = [configured, "clang", "clang-23", "clang-22", "clang-21", "clang-20", "clang-19", "clang-18", "clang-17"]
    for candidate in candidates:
        if candidate and shutil.which(candidate):
            return candidate
    raise ParthaError(
        "Clang/LLVM was not found",
        hint="install Clang 17 or newer, or set PARTHA_CLANG=/path/to/clang",
    )


def runtime_file(name: str) -> Path:
    package_dir = Path(__file__).resolve().parent
    candidates = [
        package_dir / "runtime" / name,
        package_dir.parent / "runtime" / name,
        Path.cwd() / "runtime" / name,
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise ParthaError(f"Partha runtime file '{name}' was not found")


def parse_and_check(source: str) -> tuple[Program, object, int]:
    program = Parser(source).parse()
    result = SemanticAnalyzer(program).analyze()
    return program, result, 0


def compile_source(
    source: str,
    *,
    filename: str = "main.partha",
    target: str = "native",
    output: Path | None = None,
    opt_level: str = "2",
    emit_llvm: Path | None = None,
    emit_optimized_llvm: Path | None = None,
    optimize_ast: bool = True,
    check_only: bool = False,
) -> CompileResult:
    if target not in {"native", "wasm", "web"}:
        raise ParthaError(f"unknown target '{target}'", hint="use native, wasm, or web")
    if opt_level not in {"0", "1", "2", "3", "s", "z"}:
        raise ParthaError(f"unknown optimization level '{opt_level}'")

    program = Parser(source).parse()
    semantic = SemanticAnalyzer(program).analyze()
    optimizer = Optimizer(enabled=optimize_ast and opt_level != "0")
    program = optimizer.optimize(program)
    semantic.program = program

    codegen_target = "wasm" if target in {"wasm", "web"} else "native"
    llvm_ir = LLVMCodeGenerator(semantic, target=codegen_target, module_name=filename).generate()

    if check_only:
        return CompileResult(program, llvm_ir, None, optimizer_changes=optimizer.changes)

    if output is None:
        stem = Path(filename).stem or "partha-app"
        output = Path(stem + (".wasm" if target == "wasm" else ""))

    output = Path(output)
    llvm_path = emit_llvm
    temp_dir: tempfile.TemporaryDirectory | None = None
    if llvm_path is None:
        temp_dir = tempfile.TemporaryDirectory(prefix="partha-")
        llvm_path = Path(temp_dir.name) / "program.ll"
    llvm_path.parent.mkdir(parents=True, exist_ok=True)
    llvm_path.write_text(llvm_ir, encoding="utf-8")

    try:
        clang = find_clang()
        web_files: list[Path] | None = None
        if target == "web":
            output.mkdir(parents=True, exist_ok=True)
            wasm_output = output / "app.wasm"
            _compile_wasm(clang, llvm_path, wasm_output, opt_level)
            web_files = generate_web(program, output, Path(filename).stem + '.partha')
            host = runtime_file("partha_host.js")
            shutil.copyfile(host, output / "partha_host.js")
            web_files.extend([wasm_output, output / "partha_host.js"])
            final_output = output
        elif target == "wasm":
            output.parent.mkdir(parents=True, exist_ok=True)
            _compile_wasm(clang, llvm_path, output, opt_level)
            final_output = output
        else:
            output.parent.mkdir(parents=True, exist_ok=True)
            runtime_c = runtime_file("partha_runtime.c")
            command = [
                clang,
                f"-O{opt_level}",
                str(llvm_path),
                str(runtime_c),
                "-lm",
                "-o",
                str(output),
            ]
            _run(command, "native compilation")
            final_output = output

        optimized_path = None
        if emit_optimized_llvm is not None:
            emit_optimized_llvm.parent.mkdir(parents=True, exist_ok=True)
            command = [clang, "-S", "-emit-llvm", f"-O{opt_level}"]
            if codegen_target == "wasm":
                command.append("--target=wasm32-unknown-unknown")
            command.extend([str(llvm_path), "-o", str(emit_optimized_llvm)])
            _run(command, "LLVM optimization")
            optimized_path = emit_optimized_llvm

        return CompileResult(
            program=program,
            llvm_ir=llvm_ir,
            output=final_output,
            llvm_path=emit_llvm,
            optimized_llvm_path=optimized_path,
            web_files=web_files,
            optimizer_changes=optimizer.changes,
        )
    finally:
        if temp_dir is not None:
            temp_dir.cleanup()


def _compile_wasm(clang: str, llvm_path: Path, output: Path, opt_level: str) -> None:
    command = [
        clang,
        "--target=wasm32-unknown-unknown",
        "-nostdlib",
        f"-O{opt_level}",
        "-Wl,--no-entry",
        "-Wl,--export=main",
        "-Wl,--export=partha_alloc",
        "-Wl,--export-memory",
        "-Wl,--allow-undefined",
        str(llvm_path),
        "-o",
        str(output),
    ]
    _run(command, "WebAssembly compilation")


def _run(command: list[str], what: str) -> None:
    completed = subprocess.run(command, text=True, capture_output=True)
    if completed.returncode != 0:
        details = (completed.stderr or completed.stdout).strip()
        raise ParthaError(f"{what} failed: {details}")


def ast_to_json(program: Program) -> str:
    def default(value):
        if dataclasses.is_dataclass(value):
            return dataclasses.asdict(value)
        return str(value)

    return json.dumps(dataclasses.asdict(program), indent=2, default=default)
