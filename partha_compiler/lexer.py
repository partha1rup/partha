from __future__ import annotations

import re
from dataclasses import dataclass

from .diagnostics import ParthaError, Span


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    span: Span

    def lower(self) -> str:
        return self.value.lower()


URL_RE = re.compile(r"(?:https?://|mailto:|tel:)[^\s\"']+")
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
MULTI_OPS = ("==", "!=", "<=", ">=", "+=", "-=", "*=", "/=", "%=", "->")
SINGLE_OPS = set("=+-*/%<>()[],:.")


def _strip_comment(line: str) -> str:
    """Remove # comments while preserving # inside strings and URLs."""
    in_string = False
    escaped = False
    i = 0
    while i < len(line):
        ch = line[i]
        if escaped:
            escaped = False
        elif ch == "\\" and in_string:
            escaped = True
        elif ch == '"':
            in_string = not in_string
        elif ch == "#" and not in_string:
            # A URL fragment is part of a URL, not a comment.
            prefix = line[:i]
            if "://" in prefix and " " not in prefix.rsplit("://", 1)[-1]:
                i += 1
                continue
            return line[:i].rstrip()
        i += 1
    return line.rstrip()


def _decode_string(raw: str, span: Span) -> str:
    out: list[str] = []
    i = 0
    escapes = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            if nxt not in escapes:
                raise ParthaError(f"unknown escape sequence \\{nxt}", span)
            out.append(escapes[nxt])
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


class Lexer:
    """Indentation-aware lexer for core Partha and Partha Easy Mode."""

    def __init__(self, source: str):
        self.source = source.replace("\r\n", "\n").replace("\r", "\n")

    def tokenize(self) -> list[Token]:
        tokens: list[Token] = []
        indent_stack = [0]
        lines = self.source.split("\n")

        for line_no, raw_line in enumerate(lines, start=1):
            expanded = raw_line.expandtabs(4)
            line = _strip_comment(expanded)
            if not line.strip():
                continue
            if line.strip().lower().startswith(("<script", "</script")):
                continue

            indent = len(line) - len(line.lstrip(" "))
            span = Span(line_no, indent + 1)
            if indent > indent_stack[-1]:
                indent_stack.append(indent)
                tokens.append(Token("INDENT", "", span))
            elif indent < indent_stack[-1]:
                while indent_stack and indent < indent_stack[-1]:
                    indent_stack.pop()
                    tokens.append(Token("DEDENT", "", span))
                if not indent_stack or indent != indent_stack[-1]:
                    raise ParthaError(
                        "indentation does not match an earlier block",
                        span,
                        "align this line with the block it belongs to",
                    )

            self._tokenize_line(line, line_no, tokens)
            tokens.append(Token("NEWLINE", "", Span(line_no, len(line) + 1)))

        last_line = max(1, len(lines))
        while len(indent_stack) > 1:
            indent_stack.pop()
            tokens.append(Token("DEDENT", "", Span(last_line, 1)))
        tokens.append(Token("EOF", "", Span(last_line, 1)))
        return tokens

    def _tokenize_line(self, line: str, line_no: int, tokens: list[Token]) -> None:
        i = 0
        while i < len(line):
            ch = line[i]
            if ch.isspace():
                i += 1
                continue
            span = Span(line_no, i + 1)

            url = URL_RE.match(line, i)
            if url:
                value = url.group(0).rstrip(".,;")
                tokens.append(Token("URL", value, span))
                i += len(value)
                continue

            if ch == '"':
                j = i + 1
                escaped = False
                while j < len(line):
                    if escaped:
                        escaped = False
                    elif line[j] == "\\":
                        escaped = True
                    elif line[j] == '"':
                        break
                    j += 1
                if j >= len(line):
                    raise ParthaError("unterminated string", span, 'close the text with a " character')
                raw = line[i + 1:j]
                tokens.append(Token("STRING", _decode_string(raw, span), span))
                i = j + 1
                continue

            number = NUMBER_RE.match(line, i)
            if number:
                tokens.append(Token("NUMBER", number.group(0), span))
                i = number.end()
                continue

            ident = IDENT_RE.match(line, i)
            if ident:
                tokens.append(Token("IDENT", ident.group(0), span))
                i = ident.end()
                continue

            matched = False
            for op in MULTI_OPS:
                if line.startswith(op, i):
                    tokens.append(Token("OP", op, span))
                    i += len(op)
                    matched = True
                    break
            if matched:
                continue

            if ch in SINGLE_OPS:
                tokens.append(Token("OP", ch, span))
                i += 1
                continue

            raise ParthaError(f"unexpected character {ch!r}", span)
