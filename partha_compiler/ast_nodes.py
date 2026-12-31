from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .diagnostics import Span


@dataclass
class TypeRef:
    name: str
    args: list["TypeRef"] = field(default_factory=list)
    span: Span = field(default_factory=Span)

    def __str__(self) -> str:
        if self.args:
            return f"{self.name}[{', '.join(str(a) for a in self.args)}]"
        return self.name


@dataclass
class Node:
    span: Span = field(default_factory=Span, kw_only=True)


# Expressions -----------------------------------------------------------------

@dataclass
class Literal(Node):
    value: Any = None
    literal_type: str = "void"  # int, float, bool, string
    resolved_type: TypeRef | None = None


@dataclass
class Variable(Node):
    name: str = ""
    symbol_id: int | None = None
    resolved_type: TypeRef | None = None


@dataclass
class Binary(Node):
    op: str = ""
    left: Any = None
    right: Any = None
    resolved_type: TypeRef | None = None


@dataclass
class Unary(Node):
    op: str = ""
    operand: Any = None
    resolved_type: TypeRef | None = None


@dataclass
class Call(Node):
    name: str = ""
    args: list[Any] = field(default_factory=list)
    resolved_type: TypeRef | None = None
    builtin: bool = False
    call_kind: str = ""  # builtin, function, constructor, extern


@dataclass
class Member(Node):
    target: Any = None
    field_name: str = ""
    field_index: int | None = None
    resolved_type: TypeRef | None = None


@dataclass
class ListLiteral(Node):
    items: list[Any] = field(default_factory=list)
    resolved_type: TypeRef | None = None


@dataclass
class Index(Node):
    target: Any = None
    index: Any = None
    resolved_type: TypeRef | None = None


@dataclass
class InputExpr(Node):
    prompt: str = ""
    input_type: str = "string"
    resolved_type: TypeRef | None = None


@dataclass
class ToString(Node):
    operand: Any = None
    resolved_type: TypeRef | None = None


# Statements ------------------------------------------------------------------

@dataclass
class VarDecl(Node):
    name: str = ""
    value: Any = None
    declared_type: TypeRef | None = None
    constant: bool = False
    symbol_id: int | None = None
    resolved_type: TypeRef | None = None


@dataclass
class Assign(Node):
    name: str = ""
    value: Any = None
    symbol_id: int | None = None
    resolved_type: TypeRef | None = None


@dataclass
class Print(Node):
    value: Any = None
    display: bool = False  # show/dikhao versus say/bolo


@dataclass
class ExprStmt(Node):
    value: Any = None


@dataclass
class If(Node):
    condition: Any = None
    then_body: list[Any] = field(default_factory=list)
    else_body: list[Any] = field(default_factory=list)


@dataclass
class While(Node):
    condition: Any = None
    body: list[Any] = field(default_factory=list)


@dataclass
class Repeat(Node):
    count: Any = None
    body: list[Any] = field(default_factory=list)


@dataclass
class ForRange(Node):
    name: str = ""
    start: Any = None
    end: Any = None
    body: list[Any] = field(default_factory=list)
    symbol_id: int | None = None


@dataclass
class ForEach(Node):
    name: str = ""
    iterable: Any = None
    body: list[Any] = field(default_factory=list)
    symbol_id: int | None = None
    item_type: TypeRef | None = None


@dataclass
class Return(Node):
    value: Any = None


@dataclass
class Break(Node):
    pass


@dataclass
class Continue(Node):
    pass


@dataclass
class Page(Node):
    title: str = ""


@dataclass
class Heading(Node):
    value: Any = None
    level: int = 1


@dataclass
class Text(Node):
    value: Any = None
    style: str = ""  # "", "bold", or "privacy"


@dataclass
class Link(Node):
    label: str = ""
    url: Any = None
    new_tab: bool = False


@dataclass
class Button(Node):
    label: str = ""
    actions: list[Any] = field(default_factory=list)


@dataclass
class MemberAssign(Node):
    target_name: str = ""
    field_name: str = ""
    value: Any = None
    symbol_id: int | None = None
    field_index: int | None = None
    struct_type: TypeRef | None = None
    field_type: TypeRef | None = None


@dataclass
class Section(Node):
    title: str = ""


@dataclass
class Card(Node):
    title: str = ""
    price: str = ""
    description: str = ""


@dataclass
class Badge(Node):
    text: str = ""


@dataclass
class Analytics(Node):
    measurement_id: str = ""


@dataclass
class Step(Node):
    title: str = ""
    description: str = ""


@dataclass
class FormField(Node):
    label: str = ""
    field_type: str = "text"  # text, number, whatsapp, tel, email, choice
    placeholder: str = ""
    hint: str = ""
    error: str = ""
    message_name: str = ""
    required: bool = True
    min_length: int | None = None
    max_length: int | None = None
    min_value: int | None = None
    max_value: int | None = None
    options: list[str] = field(default_factory=list)


@dataclass
class Form(Node):
    title: str = ""
    whatsapp_number: str = ""
    message_first_line: str = ""
    message_last_line: str = ""
    fields: list[FormField] = field(default_factory=list)
    submit_label: str = "Submit"
    after_text: str = ""
    secure_text: str = ""


@dataclass
class Message(Node):
    value: Any = None


@dataclass
class Parameter:
    name: str
    type: TypeRef
    span: Span = field(default_factory=Span)
    symbol_id: int | None = None


@dataclass
class Function(Node):
    name: str = ""
    params: list[Parameter] = field(default_factory=list)
    return_type: TypeRef = field(default_factory=lambda: TypeRef("void"))
    body: list[Any] = field(default_factory=list)
    external: bool = False
    variadic: bool = False


@dataclass
class StructField:
    name: str
    type: TypeRef
    default: Any = None
    span: Span = field(default_factory=Span)


@dataclass
class StructDecl(Node):
    name: str = ""
    fields: list[StructField] = field(default_factory=list)


@dataclass
class Program(Node):
    functions: list[Function] = field(default_factory=list)
    structs: list[StructDecl] = field(default_factory=list)
    body: list[Any] = field(default_factory=list)
    language: str = "hinglish"
