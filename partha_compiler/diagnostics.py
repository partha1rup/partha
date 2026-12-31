from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Span:
    line: int = 1
    column: int = 1
    end_line: int | None = None
    end_column: int | None = None


class ParthaError(Exception):
    """A user-facing compiler diagnostic with a source location."""

    def __init__(self, message: str, span: Span | None = None, hint: str | None = None):
        super().__init__(message)
        self.message = message
        self.span = span or Span()
        self.hint = hint

    def format(self, filename: str = "<input>", source: str | None = None) -> str:
        lines = [f"{filename}:{self.span.line}:{self.span.column}: error: {self.message}"]
        if source:
            source_lines = source.splitlines()
            if 1 <= self.span.line <= len(source_lines):
                text = source_lines[self.span.line - 1]
                lines.append(f"  {text}")
                lines.append("  " + " " * max(0, self.span.column - 1) + "^")
        if self.hint:
            lines.append(f"  hint: {self.hint}")
        return "\n".join(lines)
