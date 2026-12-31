from __future__ import annotations

import html
import json
from pathlib import Path

from .ast_nodes import *
from .web_form import generate_form_page


def _literal_text(expr) -> str | None:
    if isinstance(expr, Literal):
        return str(expr.value)
    return None


def _js_expr(expr, variables: dict[str, object]) -> str:
    if isinstance(expr, Literal):
        return json.dumps(expr.value)
    if isinstance(expr, Variable):
        return expr.name.replace(" ", "_")
    if isinstance(expr, Binary):
        op = {"and": "&&", "or": "||"}.get(expr.op, expr.op)
        if expr.op == "+" and getattr(expr, "resolved_type", None) is not None and expr.resolved_type.name == "string":
            return f"String({_js_expr(expr.left, variables)}) + String({_js_expr(expr.right, variables)})"
        return f"({_js_expr(expr.left, variables)} {op} {_js_expr(expr.right, variables)})"
    if isinstance(expr, Unary):
        return f"({'!' if expr.op == 'not' else '-'}{_js_expr(expr.operand, variables)})"
    if isinstance(expr, ToString):
        return f"String({_js_expr(expr.operand, variables)})"
    if isinstance(expr, Member):
        return f"{_js_expr(expr.target, variables)}.{expr.field_name}"
    if isinstance(expr, Index):
        return f"{_js_expr(expr.target, variables)}[{_js_expr(expr.index, variables)}]"
    if isinstance(expr, ListLiteral):
        return "[" + ", ".join(_js_expr(item, variables) for item in expr.items) + "]"
    return "''"


def generate_web(program: Program, output_dir: Path, page_name: str = "hello.partha") -> list[Path]:
    """Generate a deployable web app from Partha UI statements.

    The same program is also compiled to app.wasm by the compiler driver.
    UI statements become semantic HTML; button actions become JavaScript
    handlers for immediate browser interaction; console output from the
    WASM module is shown in the page output area.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(isinstance(stmt, Form) for stmt in program.body):
        return generate_form_page(program, output_dir, page_name)
    title = "Partha App"
    body: list[str] = []
    scripts: list[str] = []
    variables: dict[str, object] = {}
    dynamic_headings: list[tuple[str, object]] = []
    button_id = 0
    heading_count = 0
    text_count = 0
    card_buffer: list[str] = []

    def flush_cards() -> None:
        if card_buffer:
            body.append('<div class="card-grid">' + "".join(card_buffer) + "</div>")
            card_buffer.clear()

    for stmt in program.body:
        if isinstance(stmt, Card):
            price = f'<p class="price">{html.escape(stmt.price)}</p>' if stmt.price else ""
            card_buffer.append(
                f'<article class="package-card"><h3>{html.escape(stmt.title)}</h3>{price}'
                f'<p>{html.escape(stmt.description)}</p></article>'
            )
            continue
        flush_cards()
        if isinstance(stmt, Page):
            title = stmt.title
        elif isinstance(stmt, VarDecl):
            js_name = stmt.name.replace(" ", "_")
            variables[stmt.name] = stmt.value
            scripts.append(f"let {js_name} = {_js_expr(stmt.value, variables)};")
        elif isinstance(stmt, Section):
            body.append(f'<h2 class="section-title">{html.escape(stmt.title)}</h2>')
        elif isinstance(stmt, Heading):
            heading_count += 1
            css_class = "hero-title" if heading_count == 1 else "section-title"
            text = _literal_text(stmt.value)
            if text is not None:
                body.append(f'<h1 class="{css_class}">{html.escape(text)}</h1>')
            else:
                hid = f"heading-{len(dynamic_headings)}"
                dynamic_headings.append((hid, stmt.value))
                body.append(f'<h1 class="{css_class}" id="{hid}"></h1>')
        elif isinstance(stmt, (Text, Print)):
            text_count += 1
            css_class = "lead" if text_count == 1 else "body-text"
            text = _literal_text(stmt.value)
            if text is not None:
                body.append(f'<p class="{css_class}">{html.escape(text)}</p>')
            else:
                pid = f"text-{len(body)}"
                dynamic_headings.append((pid, stmt.value))
                body.append(f'<p class="{css_class}" id="{pid}"></p>')
        elif isinstance(stmt, Link):
            url = _literal_text(stmt.url)
            if url is None and isinstance(stmt.url, Variable):
                declared = variables.get(stmt.url.name)
                url = _literal_text(declared) if declared is not None else "#"
            target = ' target="_blank" rel="noopener noreferrer"' if stmt.new_tab else ""
            body.append(
                f'<p class="link-row"><a class="cta-link" href="{html.escape(url or "#", quote=True)}"{target}>{html.escape(stmt.label)}</a></p>'
            )
        elif isinstance(stmt, Button):
            button_id += 1
            fn_name = f"parthaButton{button_id}"
            body.append(f'<button type="button" onclick="{fn_name}()">{html.escape(stmt.label)}</button>')
            actions: list[str] = []
            for action in stmt.actions:
                if isinstance(action, (Message, Print, Text, Heading)):
                    actions.append(
                        f"document.getElementById('message').textContent = String({_js_expr(action.value, variables)});"
                    )
                elif isinstance(action, MemberAssign):
                    actions.append(f"{action.target_name.replace(' ', '_')}.{action.field_name} = {_js_expr(action.value, variables)};")
                elif isinstance(action, (Assign, VarDecl)):
                    actions.append(f"{action.name.replace(' ', '_')} = {_js_expr(action.value, variables)};")
                elif isinstance(action, ExprStmt):
                    actions.append(f"{_js_expr(action.value, variables)};")
            actions.append("parthaRefresh();")
            scripts.append(f"function {fn_name}() {{ " + " ".join(actions) + " }")

    flush_cards()
    has_ui = any(isinstance(stmt, (Page, Heading, Text, Link, Button, Section, Card)) for stmt in program.body)
    refresh_lines = []
    for element_id, expr in dynamic_headings:
        refresh_lines.append(
            f"document.getElementById({json.dumps(element_id)}).textContent = String({_js_expr(expr, variables)});"
        )
    scripts.append("function parthaRefresh() { " + " ".join(refresh_lines) + " }")
    scripts.append("parthaRefresh();")

    wasm_script = "" if has_ui else """<script type="module">
    import { runParthaWasm } from './partha_host.js';
    const output = document.getElementById('output');
    try {
      const response = await fetch('./app.wasm');
      if (response.ok) {
        const bytes = await response.arrayBuffer();
        await runParthaWasm(bytes, {
          write: (text) => { output.textContent += text + '\\n'; },
        });
      }
    } catch (error) {
      output.textContent += String(error) + '\\n';
    }
  </script>"""

    index = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <main class="card">
    {chr(10).join(body)}
    <p id="message" role="status"></p>
    {"" if has_ui else '<pre id="output" aria-label="Program output"></pre>'}
  </main>
  <script>
{chr(10).join(scripts)}
  </script>
  {wasm_script}
</body>
</html>
"""
    styles = """* { box-sizing: border-box; }
body { margin: 0; font-family: Inter, system-ui, -apple-system, Segoe UI, sans-serif; background: radial-gradient(circle at top left, #14532d 0, #0b0b0f 42%); color: #fff; min-height: 100vh; }
.card { max-width: 1040px; margin: 0 auto; padding: 56px 28px 72px; }
.hero-title { font-size: clamp(2.4rem, 7vw, 5rem); line-height: 1.02; margin: 18px 0; letter-spacing: -0.04em; }
.lead { font-size: clamp(1.05rem, 2.5vw, 1.35rem); line-height: 1.65; color: #d4d4d8; max-width: 760px; }
.section-title { font-size: clamp(1.7rem, 4vw, 2.6rem); margin: 56px 0 18px; letter-spacing: -0.03em; }
.body-text { color: #d4d4d8; line-height: 1.7; font-size: 1.05rem; }
.link-row { display: inline-block; margin: 10px 10px 10px 0; }
.cta-link { display: inline-block; background: #16a34a; color: white; text-decoration: none; font-weight: 800; padding: 14px 22px; border-radius: 999px; box-shadow: 0 12px 32px rgba(22,163,74,.35); }
.cta-link:hover { background: #22c55e; }
button { background: #fff; color: #052e16; border: 0; border-radius: 999px; padding: 14px 22px; font-weight: 800; cursor: pointer; margin: 10px 10px 10px 0; }
button:hover { background: #bbf7d0; }
.card-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 18px; margin: 22px 0; }
.package-card { background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.12); border-radius: 22px; padding: 24px; backdrop-filter: blur(10px); }
.package-card h3 { margin: 0 0 10px; font-size: 1.25rem; }
.package-card p { color: #d4d4d8; line-height: 1.6; }
.package-card .price { color: #4ade80; font-size: 1.8rem; font-weight: 900; margin: 8px 0; }
#message { color: #bbf7d0; font-weight: 700; min-height: 1.5em; }
pre { white-space: pre-wrap; color: #d4d4d8; }
@media (max-width: 640px) { .card { padding: 36px 20px 56px; } .cta-link, button { width: 100%; text-align: center; } .link-row { display: block; margin-right: 0; } }
"""
    files = []
    for name, content in {page_name: index, "styles.css": styles}.items():
        path = output_dir / name
        path.write_text(content, encoding="utf-8")
        files.append(path)
    return files
