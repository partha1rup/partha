from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from partha_compiler import compile_source
from partha_compiler.diagnostics import ParthaError
from partha_compiler.lexer import Lexer
from partha_compiler.parser import Parser


ROOT = Path(__file__).resolve().parents[1]


def run_native(source: str, stdin: str = "") -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as temp:
        output = Path(temp) / "app"
        compile_source(source, target="native", output=output)
        return subprocess.run([str(output)], input=stdin, text=True, capture_output=True, timeout=10)


class LexerParserTests(unittest.TestCase):
    def test_indentation_tokens(self):
        tokens = Lexer("agar sach hai\n    bolo \"haan\"\n").tokenize()
        kinds = [token.kind for token in tokens]
        self.assertIn("INDENT", kinds)
        self.assertIn("DEDENT", kinds)

    def test_easy_link_ast(self):
        program = Parser(
            'link banao "Channel"\n    jaye https://example.com\n    naye tab mein khule\n'
        ).parse()
        link = program.body[0]
        self.assertEqual(link.label, "Channel")
        self.assertTrue(link.new_tab)
        self.assertEqual(link.url.value, "https://example.com")

    def test_bare_sentence_print(self):
        result = run_native("bolo Hello doston\n")
        self.assertEqual(result.stdout.strip(), "Hello doston")


class SemanticTests(unittest.TestCase):
    def test_type_error_is_reported(self):
        with self.assertRaises(ParthaError):
            compile_source('age: int = "twenty"\n', check_only=True)

    def test_undefined_variable_is_reported(self):
        with self.assertRaises(ParthaError):
            compile_source("bolo missing_name\n", check_only=True)

    def test_unsafe_link_is_rejected(self):
        with self.assertRaises(ParthaError):
            compile_source('link "Bad" goes to "javascript:alert(1)"\n', check_only=True)

    def test_constant_cannot_change(self):
        with self.assertRaises(ParthaError):
            compile_source("const limit = 10\nlimit = 20\n", check_only=True)


class NativeExecutionTests(unittest.TestCase):
    def test_hinglish_variables_and_condition(self):
        result = run_native(
            """
bhasha hinglish
umar ko 20 rakho
agar umar 18 ya zyada hai
    bolo "adult"
nahi to
    bolo "minor"
"""
        )
        self.assertEqual(result.stdout.strip(), "adult")

    def test_functions_recursion_and_float(self):
        result = run_native(
            """
fn factorial(n: int) -> int:
    if n <= 1:
        return 1
    return n * factorial(n - 1)

print(factorial(6))
print(5 / 2)
"""
        )
        self.assertEqual(result.stdout.splitlines(), ["720", "2.5"])

    def test_lists_and_for_each(self):
        result = run_native(
            """
skills mein ye rakho
    "Video Editing"
    "Canva"

har skill ke liye
    bolo skill
bolo skills[1]
bolo len(skills)
"""
        )
        self.assertEqual(
            result.stdout.splitlines(),
            ["Video Editing", "Canva", "Canva", "2"],
        )

    def test_input(self):
        result = run_native(
            """
naam puchho "Naam? "
bolo "Hello" aur naam
""",
            stdin="Partha\n",
        )
        self.assertIn("HelloPartha", result.stdout)

    def test_short_circuit(self):
        result = run_native(
            """
fn boom() -> bool:
    print("boom")
    return true

ready = false
if ready and boom():
    print("yes")
else:
    print("safe")
"""
        )
        self.assertEqual(result.stdout.strip(), "safe")

    def test_optimizer_constant_folding_and_dead_branch(self):
        with tempfile.TemporaryDirectory() as temp:
            llvm = Path(temp) / "app.ll"
            result = compile_source(
                """
const base = 20
value = base + 22
if false:
    print("never")
print(value)
""",
                target="native",
                output=Path(temp) / "app",
                emit_llvm=llvm,
            )
            self.assertGreater(result.optimizer_changes, 0)
            self.assertNotIn("never", result.llvm_ir)
            completed = subprocess.run([str(Path(temp) / "app")], text=True, capture_output=True)
            self.assertEqual(completed.stdout.strip(), "42")

    def test_structs_and_extern_c(self):
        result = run_native((ROOT / "examples" / "structs.partha").read_text(encoding="utf-8"))
        self.assertEqual(
            result.stdout.splitlines(),
            ["User(name=Partha, age=25, active=true)", "Partha", "25", "Hello from C"],
        )

    def test_division_by_zero_runtime_error(self):
        result = run_native("value = 10\nzero = 0\nprint(value / zero)\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("division by zero", result.stderr)


class DirectExecutionTests(unittest.TestCase):
    def test_cli_accepts_partha_filename_directly(self):
        completed = subprocess.run(
            [sys.executable, "-m", "partha_compiler", str(ROOT / "examples" / "hello.partha")],
            text=True,
            capture_output=True,
            timeout=10,
            cwd=ROOT,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("Hello doston", completed.stdout)


class WebAssemblyTests(unittest.TestCase):
    def test_wasm_execution_with_node_host(self):
        with tempfile.TemporaryDirectory() as temp:
            wasm = Path(temp) / "app.wasm"
            compile_source(
                'naam ko "Partha" yaad rakho\nbolo "Hello {naam}"\nbolo 20 + 22\n',
                target="wasm",
                output=wasm,
            )
            self.assertTrue(wasm.exists())
            self.assertGreater(wasm.stat().st_size, 100)
            completed = subprocess.run(
                ["node", str(ROOT / "runtime" / "partha_host.js"), str(wasm)],
                text=True,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(completed.stdout.splitlines(), ["Hello Partha", "42"])

    def test_web_target_generates_app(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "dist"
            source = (ROOT / "examples" / "counter-web.partha").read_text(encoding="utf-8")
            result = compile_source(source, filename="counter-web.partha", target="web", output=output)
            self.assertTrue((output / "counter-web.partha").exists())
            self.assertTrue((output / "app.wasm").exists())
            html = (output / "counter-web.partha").read_text(encoding="utf-8")
            self.assertIn("Mera YouTube Channel", html)
            self.assertIn("Ek Badhao", html)
            self.assertIn("count = (count + 1)", html)
            self.assertTrue(result.web_files)

    def test_web_landing_sections_and_cards(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "dist"
            source = (ROOT / "examples" / "landing-page.partha").read_text(encoding="utf-8")
            compile_source(source, filename="landing-page.partha", target="web", output=output)
            html = (output / "landing-page.partha").read_text(encoding="utf-8")
            self.assertIn("Learn Digital Skills. Build Your Future.", html)
            self.assertIn("Marketing Package", html)
            self.assertIn("Finance Package", html)
            self.assertIn("card-grid", html)
            self.assertNotIn('id="output"', html)


    def test_web_form_hi_partha_matches_netlify_page(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "dist"
            source = (ROOT / "examples" / "hi.partha").read_text(encoding="utf-8")
            compile_source(source, filename="hi.partha", target="web", output=output)
            html = (output / "hi.partha").read_text(encoding="utf-8")
            for expected in [
                "Digital Platform Selection Form",
                "60-second form",
                "Your Full Name",
                "Your Active WhatsApp Number",
                "House Wife",
                "Submit on WhatsApp",
                "916001433476",
                "G-NS63570YDZ",
                "0 of 6 answered",
            ]:
                self.assertIn(expected, html)


if __name__ == "__main__":
    unittest.main()
