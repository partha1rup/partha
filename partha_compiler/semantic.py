from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse

from .ast_nodes import *
from .diagnostics import ParthaError

INT = TypeRef("int")
FLOAT = TypeRef("float")
BOOL = TypeRef("bool")
STRING = TypeRef("string")
VOID = TypeRef("void")


@dataclass
class Symbol:
    id: int
    name: str
    type: TypeRef
    constant: bool = False


@dataclass
class SemanticResult:
    program: Program
    symbols: dict[str, list[Symbol]] = field(default_factory=dict)
    structs: dict[str, StructDecl] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def is_numeric(t: TypeRef) -> bool:
    return t.name in {"int", "float"} and not t.args


def same_type(a: TypeRef, b: TypeRef) -> bool:
    return a.name == b.name and len(a.args) == len(b.args) and all(
        same_type(x, y) for x, y in zip(a.args, b.args)
    )


def assignable(target: TypeRef, value: TypeRef) -> bool:
    return same_type(target, value) or (target.name == "float" and value.name == "int")


class SemanticAnalyzer:
    """Name resolution, scope checking, and static type checking."""

    def __init__(self, program: Program):
        self.program = program
        self.functions: dict[str, Function] = {}
        self.structs: dict[str, StructDecl] = {}
        self.scopes: list[dict[str, Symbol]] = []
        self.next_symbol_id = 1
        self.current_context = "__top__"
        self.symbols: dict[str, list[Symbol]] = {}
        self.return_type: TypeRef = VOID
        self.in_function = False
        self.loop_depth = 0
        self.warnings: list[str] = []

    def analyze(self) -> SemanticResult:
        for struct in self.program.structs:
            if struct.name in self.structs:
                raise ParthaError(f"struct '{struct.name}' is already defined", struct.span)
            self.structs[struct.name] = struct
        for struct in self.program.structs:
            seen_fields = set()
            self.scopes = [{}]
            for field_ in struct.fields:
                if field_.name in seen_fields:
                    raise ParthaError(f"field '{field_.name}' is repeated in struct '{struct.name}'", field_.span)
                seen_fields.add(field_.name)
                if field_.type.name == struct.name:
                    raise ParthaError("a struct cannot contain itself directly", field_.span)
                self.validate_type(field_.type, field_.span)
                if field_.default is not None:
                    default_type = self.analyze_expr(field_.default, field_.type)
                    if not assignable(field_.type, default_type):
                        raise ParthaError(f"default for '{field_.name}' must be {field_.type}", field_.span)
        for fn in self.program.functions:
            if fn.name in self.functions:
                raise ParthaError(f"function '{fn.name}' is already defined", fn.span)
            self.validate_type(fn.return_type, fn.span, allow_void=True)
            seen_params = set()
            for param in fn.params:
                self.validate_type(param.type, param.span)
                if param.name in seen_params:
                    raise ParthaError(f"parameter '{param.name}' is repeated", param.span)
                seen_params.add(param.name)
            self.functions[fn.name] = fn

        main_fn = self.functions.get("main")
        if main_fn and self.program.body:
            raise ParthaError(
                "use either top-level code or fn main(), not both",
                main_fn.span,
                "move the top-level lines inside fn main()",
            )
        if main_fn:
            if main_fn.external:
                raise ParthaError("fn main() cannot be extern", main_fn.span)
            if main_fn.params:
                raise ParthaError("fn main() cannot take parameters", main_fn.span)
            if main_fn.return_type.name not in {"void", "int"}:
                raise ParthaError("fn main() must return void or int", main_fn.span)

        for fn in self.program.functions:
            if fn.external:
                continue
            self.current_context = fn.name
            self.symbols[fn.name] = []
            self.scopes = [{}]
            self.return_type = fn.return_type
            self.in_function = True
            self.loop_depth = 0
            for param in fn.params:
                symbol = self.define(param.name, param.type, param.span)
                param.symbol_id = symbol.id
            self.analyze_block(fn.body, new_scope=False)
            if fn.return_type.name != "void" and not self.block_returns(fn.body):
                raise ParthaError(
                    f"function '{fn.name}' must return {fn.return_type} on every path",
                    fn.span,
                )

        if self.program.body or not main_fn:
            self.current_context = "__top__"
            self.symbols["__top__"] = []
            self.scopes = [{}]
            self.return_type = VOID
            self.in_function = False
            self.loop_depth = 0
            self.analyze_block(self.program.body, new_scope=False)

        return SemanticResult(self.program, self.symbols, self.structs, self.warnings)

    def validate_type(self, t: TypeRef, span, allow_void: bool = False) -> None:
        if t.name == "void" and not allow_void:
            raise ParthaError("void cannot be used as a value type", span)
        if t.name == "list":
            if len(t.args) != 1:
                raise ParthaError("list needs an item type, such as list[string]", span)
            self.validate_type(t.args[0], span)
        elif t.name not in {"int", "float", "bool", "string", "void"} and t.name not in self.structs:
            raise ParthaError(f"unknown type '{t}'", span, "use int, float, bool, string, or list[...]")

    def define(self, name: str, type_: TypeRef, span, constant: bool = False) -> Symbol:
        if name in self.scopes[-1]:
            raise ParthaError(f"'{name}' is already defined in this block", span)
        symbol = Symbol(self.next_symbol_id, name, type_, constant)
        self.next_symbol_id += 1
        self.scopes[-1][name] = symbol
        self.symbols.setdefault(self.current_context, []).append(symbol)
        return symbol

    def lookup(self, name: str) -> Symbol | None:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def block_returns(self, body: list) -> bool:
        for stmt in body:
            if isinstance(stmt, Return):
                return True
            if isinstance(stmt, If) and stmt.else_body:
                if self.block_returns(stmt.then_body) and self.block_returns(stmt.else_body):
                    return True
        return False

    def analyze_block(self, body: list, new_scope: bool = True) -> None:
        if new_scope:
            self.scopes.append({})
        try:
            for stmt in body:
                self.analyze_stmt(stmt)
        finally:
            if new_scope:
                self.scopes.pop()

    def analyze_stmt(self, stmt) -> None:
        if isinstance(stmt, VarDecl):
            if stmt.declared_type:
                self.validate_type(stmt.declared_type, stmt.span)
            value_type = self.analyze_expr(stmt.value, stmt.declared_type)
            target_type = stmt.declared_type or value_type
            if not assignable(target_type, value_type):
                raise ParthaError(
                    f"cannot store {value_type} in '{stmt.name}' of type {target_type}",
                    stmt.span,
                )
            existing = self.lookup(stmt.name)
            if existing is not None and stmt.declared_type is None:
                # Easy Mode reuses "rakho" for updating an existing value.
                if existing.constant:
                    raise ParthaError(f"'{stmt.name}' is constant and cannot be changed", stmt.span)
                if not assignable(existing.type, value_type):
                    raise ParthaError(
                        f"cannot store {value_type} in '{stmt.name}' of type {existing.type}",
                        stmt.span,
                    )
                stmt.symbol_id = existing.id
                stmt.resolved_type = existing.type
            else:
                symbol = self.define(stmt.name, target_type, stmt.span, stmt.constant)
                stmt.symbol_id = symbol.id
                stmt.resolved_type = target_type
            return

        if isinstance(stmt, Assign):
            symbol = self.lookup(stmt.name)
            if symbol is None:
                raise ParthaError(f"'{stmt.name}' is not defined yet", stmt.span,
                                  f"create it first, such as: {stmt.name} = value")
            if symbol.constant:
                raise ParthaError(f"'{stmt.name}' is constant and cannot be changed", stmt.span)
            value_type = self.analyze_expr(stmt.value, symbol.type)
            if not assignable(symbol.type, value_type):
                raise ParthaError(
                    f"cannot store {value_type} in '{stmt.name}' of type {symbol.type}",
                    stmt.span,
                )
            stmt.symbol_id = symbol.id
            stmt.resolved_type = symbol.type
            return

        if isinstance(stmt, MemberAssign):
            symbol = self.lookup(stmt.target_name)
            if symbol is None:
                raise ParthaError(f"'{stmt.target_name}' is not defined yet", stmt.span)
            if symbol.constant:
                raise ParthaError(f"'{stmt.target_name}' is constant and cannot be changed", stmt.span)
            struct = self.structs.get(symbol.type.name)
            if struct is None:
                raise ParthaError(f"'{stmt.target_name}' is {symbol.type}, not a struct", stmt.span)
            field_index = next((i for i, f in enumerate(struct.fields) if f.name == stmt.field_name), None)
            if field_index is None:
                raise ParthaError(f"struct '{struct.name}' has no field '{stmt.field_name}'", stmt.span)
            field_type = struct.fields[field_index].type
            value_type = self.analyze_expr(stmt.value, field_type)
            if not assignable(field_type, value_type):
                raise ParthaError(f"field '{stmt.field_name}' needs {field_type}, not {value_type}", stmt.span)
            stmt.symbol_id = symbol.id
            stmt.field_index = field_index
            stmt.struct_type = symbol.type
            stmt.field_type = field_type
            return

        if isinstance(stmt, (Print, Heading, Text, Message)):
            value_type = self.analyze_expr(stmt.value)
            if value_type.name == "void":
                raise ParthaError("cannot display a void value", stmt.span)
            return

        if isinstance(stmt, ExprStmt):
            self.analyze_expr(stmt.value)
            return

        if isinstance(stmt, If):
            self.require_bool(self.analyze_expr(stmt.condition), stmt.span, "if condition")
            self.analyze_block(stmt.then_body)
            if stmt.else_body:
                self.analyze_block(stmt.else_body)
            return

        if isinstance(stmt, While):
            self.require_bool(self.analyze_expr(stmt.condition), stmt.span, "while condition")
            self.loop_depth += 1
            try:
                self.analyze_block(stmt.body)
            finally:
                self.loop_depth -= 1
            return

        if isinstance(stmt, Repeat):
            count_type = self.analyze_expr(stmt.count)
            if count_type.name != "int":
                raise ParthaError("repeat count must be an int", stmt.span)
            self.loop_depth += 1
            try:
                self.analyze_block(stmt.body)
            finally:
                self.loop_depth -= 1
            return

        if isinstance(stmt, ForRange):
            if self.analyze_expr(stmt.start).name != "int" or self.analyze_expr(stmt.end).name != "int":
                raise ParthaError("range start and end must be int values", stmt.span)
            self.scopes.append({})
            try:
                symbol = self.define(stmt.name, INT, stmt.span)
                stmt.symbol_id = symbol.id
                self.loop_depth += 1
                try:
                    self.analyze_block(stmt.body, new_scope=False)
                finally:
                    self.loop_depth -= 1
            finally:
                self.scopes.pop()
            return

        if isinstance(stmt, ForEach):
            iterable_type = self.analyze_expr(stmt.iterable)
            if iterable_type.name != "list" or len(iterable_type.args) != 1:
                raise ParthaError("for-each needs a list value", stmt.span)
            stmt.item_type = iterable_type.args[0]
            self.scopes.append({})
            try:
                symbol = self.define(stmt.name, stmt.item_type, stmt.span)
                stmt.symbol_id = symbol.id
                self.loop_depth += 1
                try:
                    self.analyze_block(stmt.body, new_scope=False)
                finally:
                    self.loop_depth -= 1
            finally:
                self.scopes.pop()
            return

        if isinstance(stmt, Return):
            if not self.in_function:
                raise ParthaError("return can only be used inside a function", stmt.span)
            if self.return_type.name == "void":
                if stmt.value is not None:
                    raise ParthaError("this function returns void, so return cannot have a value", stmt.span)
            else:
                if stmt.value is None:
                    raise ParthaError(f"return needs a {self.return_type} value", stmt.span)
                value_type = self.analyze_expr(stmt.value, self.return_type)
                if not assignable(self.return_type, value_type):
                    raise ParthaError(
                        f"cannot return {value_type} from a function returning {self.return_type}",
                        stmt.span,
                    )
            return

        if isinstance(stmt, (Break, Continue)):
            if self.loop_depth == 0:
                raise ParthaError("break/continue can only be used inside a loop", stmt.span)
            return

        if isinstance(stmt, Page):
            if not stmt.title.strip():
                raise ParthaError("page title cannot be empty", stmt.span)
            return

        if isinstance(stmt, Link):
            if not stmt.label.strip():
                raise ParthaError("link label cannot be empty", stmt.span)
            url_type = self.analyze_expr(stmt.url)
            if url_type.name != "string":
                raise ParthaError("link destination must be a string", stmt.span)
            if isinstance(stmt.url, Literal):
                self.validate_url(str(stmt.url.value), stmt.span)
            return

        if isinstance(stmt, Section):
            if not stmt.title.strip():
                raise ParthaError("section title cannot be empty", stmt.span)
            return

        if isinstance(stmt, Card):
            if not stmt.title.strip() or not stmt.description.strip():
                raise ParthaError("card title and description cannot be empty", stmt.span)
            return

        if isinstance(stmt, Badge):
            if not stmt.text.strip():
                raise ParthaError("badge text cannot be empty", stmt.span)
            return

        if isinstance(stmt, Analytics):
            if not stmt.measurement_id.strip():
                raise ParthaError("analytics measurement id cannot be empty", stmt.span)
            return

        if isinstance(stmt, Step):
            if not stmt.title.strip() or not stmt.description.strip():
                raise ParthaError("step title and description cannot be empty", stmt.span)
            return

        if isinstance(stmt, Form):
            if not stmt.title.strip():
                raise ParthaError("form title cannot be empty", stmt.span)
            if not stmt.fields:
                raise ParthaError("form needs at least one field", stmt.span)
            if stmt.whatsapp_number and not stmt.whatsapp_number.isdigit():
                raise ParthaError("WhatsApp number must contain digits only, with country code", stmt.span)
            for form_field in stmt.fields:
                if not form_field.label.strip():
                    raise ParthaError("form field label cannot be empty", form_field.span)
                if form_field.field_type not in {"text", "number", "whatsapp", "tel", "email", "choice"}:
                    raise ParthaError(f"unknown form field type '{form_field.field_type}'", form_field.span)
                if form_field.field_type == "choice" and len(form_field.options) < 2:
                    raise ParthaError(f"choice '{form_field.label}' needs at least two options", form_field.span)
                if form_field.min_value is not None and form_field.max_value is not None and form_field.min_value > form_field.max_value:
                    raise ParthaError(f"field '{form_field.label}' has an invalid value range", form_field.span)
            return

        if isinstance(stmt, Button):
            if not stmt.label.strip():
                raise ParthaError("button label cannot be empty", stmt.span)
            self.analyze_block(stmt.actions)
            return

        raise ParthaError(f"unsupported statement {type(stmt).__name__}", getattr(stmt, "span", None))

    def validate_url(self, url: str, span) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in {"https", "http", "mailto", "tel"}:
            raise ParthaError(
                f"unsafe or unsupported link address '{url}'",
                span,
                "use an https://, http://, mailto:, or tel: address",
            )
        if parsed.scheme in {"https", "http"} and not parsed.netloc:
            raise ParthaError(f"link address '{url}' is incomplete", span)

    def require_bool(self, type_: TypeRef, span, what: str) -> None:
        if type_.name != "bool":
            raise ParthaError(f"{what} must be bool, not {type_}", span)

    def analyze_expr(self, expr, expected: TypeRef | None = None) -> TypeRef:
        result: TypeRef

        if isinstance(expr, Literal):
            result = TypeRef(expr.literal_type)
        elif isinstance(expr, Variable):
            symbol = self.lookup(expr.name)
            if symbol is None:
                raise ParthaError(f"'{expr.name}' is not defined yet", expr.span,
                                  "check the spelling or create the value first")
            expr.symbol_id = symbol.id
            result = symbol.type
        elif isinstance(expr, InputExpr):
            if expr.input_type not in {"int", "float", "bool", "string"}:
                raise ParthaError(f"unsupported input type '{expr.input_type}'", expr.span)
            result = TypeRef(expr.input_type)
        elif isinstance(expr, ToString):
            operand_type = self.analyze_expr(expr.operand)
            if operand_type.name in {"void", "list"} or operand_type.name in self.structs:
                raise ParthaError(f"cannot convert {operand_type} to string", expr.span)
            result = STRING
        elif isinstance(expr, ListLiteral):
            if not expr.items:
                if expected is None or expected.name != "list":
                    raise ParthaError("empty list needs a declared type, such as list[string]", expr.span)
                result = expected
            else:
                item_expected = expected.args[0] if expected and expected.name == "list" else None
                item_type = self.analyze_expr(expr.items[0], item_expected)
                for item in expr.items[1:]:
                    other = self.analyze_expr(item, item_type)
                    if assignable(item_type, other):
                        pass
                    elif assignable(other, item_type):
                        item_type = other
                    else:
                        raise ParthaError(
                            f"list items must have one type; found {item_type} and {other}",
                            item.span,
                        )
                result = TypeRef("list", [item_type])
        elif isinstance(expr, Member):
            target_type = self.analyze_expr(expr.target)
            struct = self.structs.get(target_type.name)
            if struct is None:
                raise ParthaError(f"{target_type} has no fields", expr.span)
            field_index = next((i for i, f in enumerate(struct.fields) if f.name == expr.field_name), None)
            if field_index is None:
                raise ParthaError(f"struct '{struct.name}' has no field '{expr.field_name}'", expr.span)
            expr.field_index = field_index
            result = struct.fields[field_index].type
        elif isinstance(expr, Index):
            target_type = self.analyze_expr(expr.target)
            index_type = self.analyze_expr(expr.index)
            if target_type.name != "list" or len(target_type.args) != 1:
                raise ParthaError("only list values can be indexed", expr.span)
            if index_type.name != "int":
                raise ParthaError("list index must be an int", expr.span)
            result = target_type.args[0]
        elif isinstance(expr, Unary):
            operand_type = self.analyze_expr(expr.operand)
            if expr.op == "not":
                self.require_bool(operand_type, expr.span, "not operand")
                result = BOOL
            elif expr.op == "-" and is_numeric(operand_type):
                result = operand_type
            else:
                raise ParthaError(f"operator '{expr.op}' cannot be used with {operand_type}", expr.span)
        elif isinstance(expr, Binary):
            result = self.analyze_binary(expr)
        elif isinstance(expr, Call):
            result = self.analyze_call(expr)
        else:
            raise ParthaError(f"unsupported expression {type(expr).__name__}", getattr(expr, "span", None))

        expr.resolved_type = result
        return result

    def analyze_binary(self, expr: Binary) -> TypeRef:
        left_type = self.analyze_expr(expr.left)
        right_type = self.analyze_expr(expr.right)

        if expr.op in {"and", "or"}:
            # Hinglish "aur" also joins text: bolo "Hello" aur naam
            if expr.op == "and" and (left_type.name == "string" or right_type.name == "string"):
                if left_type.name == "list" or right_type.name == "list":
                    raise ParthaError("cannot join a list as text", expr.span)
                if left_type.name != "string":
                    expr.left = ToString(operand=expr.left, span=expr.left.span)
                    expr.left.resolved_type = STRING
                if right_type.name != "string":
                    expr.right = ToString(operand=expr.right, span=expr.right.span)
                    expr.right.resolved_type = STRING
                expr.op = "+"
                return STRING
            self.require_bool(left_type, expr.span, f"left side of '{expr.op}'")
            self.require_bool(right_type, expr.span, f"right side of '{expr.op}'")
            return BOOL

        if expr.op == "+" and (left_type.name == "string" or right_type.name == "string"):
            if left_type.name == "list" or right_type.name == "list":
                raise ParthaError("cannot join a list as text", expr.span)
            if left_type.name != "string":
                expr.left = ToString(operand=expr.left, span=expr.left.span)
                expr.left.resolved_type = STRING
            if right_type.name != "string":
                expr.right = ToString(operand=expr.right, span=expr.right.span)
                expr.right.resolved_type = STRING
            return STRING

        if expr.op in {"+", "-", "*", "/", "%"}:
            if not is_numeric(left_type) or not is_numeric(right_type):
                raise ParthaError(
                    f"operator '{expr.op}' needs numbers, not {left_type} and {right_type}",
                    expr.span,
                )
            if expr.op == "%":
                if left_type.name != "int" or right_type.name != "int":
                    raise ParthaError("operator '%' needs int values", expr.span)
                return INT
            if expr.op == "/":
                return FLOAT
            return FLOAT if "float" in {left_type.name, right_type.name} else INT

        if expr.op in {"==", "!="}:
            if is_numeric(left_type) and is_numeric(right_type):
                return BOOL
            if same_type(left_type, right_type) and left_type.name != "list" and left_type.name not in self.structs:
                return BOOL
            raise ParthaError(f"cannot compare {left_type} with {right_type}", expr.span)

        if expr.op in {"<", ">", "<=", ">="}:
            if (is_numeric(left_type) and is_numeric(right_type)) or (
                left_type.name == right_type.name == "string"
            ):
                return BOOL
            raise ParthaError(f"cannot order {left_type} and {right_type}", expr.span)

        raise ParthaError(f"unknown operator '{expr.op}'", expr.span)

    def analyze_call(self, expr: Call) -> TypeRef:
        name = expr.name
        arg_types = [self.analyze_expr(arg) for arg in expr.args]

        builtins = {"len", "str", "int", "float", "abs", "min", "max", "print", "show", "input"}
        if name in self.structs:
            expr.call_kind = "constructor"
            struct = self.structs[name]
            required = sum(1 for f in struct.fields if f.default is None)
            if not required <= len(expr.args) <= len(struct.fields):
                raise ParthaError(
                    f"struct '{name}' needs {required} to {len(struct.fields)} argument(s), got {len(expr.args)}",
                    expr.span,
                )
            for arg, arg_type, field_ in zip(expr.args, arg_types, struct.fields):
                if not assignable(field_.type, arg_type):
                    raise ParthaError(f"field '{field_.name}' needs {field_.type}, not {arg_type}", arg.span)
            return TypeRef(name)

        if name in builtins:
            expr.builtin = True
            expr.call_kind = "builtin"
            if name == "len":
                self.require_arity(expr, 1)
                if arg_types[0].name not in {"string", "list"}:
                    raise ParthaError("len() needs a string or list", expr.span)
                return INT
            if name == "str":
                self.require_arity(expr, 1)
                if arg_types[0].name in {"void", "list"}:
                    raise ParthaError("str() needs a simple value", expr.span)
                return STRING
            if name in {"int", "float"}:
                self.require_arity(expr, 1)
                if arg_types[0].name not in {"int", "float", "string", "bool"}:
                    raise ParthaError(f"{name}() cannot convert {arg_types[0]}", expr.span)
                return INT if name == "int" else FLOAT
            if name == "abs":
                self.require_arity(expr, 1)
                if not is_numeric(arg_types[0]):
                    raise ParthaError("abs() needs a number", expr.span)
                return arg_types[0]
            if name in {"min", "max"}:
                self.require_arity(expr, 2)
                if not all(is_numeric(t) for t in arg_types):
                    raise ParthaError(f"{name}() needs numbers", expr.span)
                return FLOAT if any(t.name == "float" for t in arg_types) else INT
            if name in {"print", "show"}:
                self.require_arity(expr, 1)
                if arg_types[0].name == "void":
                    raise ParthaError(f"{name}() cannot display void", expr.span)
                return VOID
            if name == "input":
                if len(arg_types) > 1 or (arg_types and arg_types[0].name != "string"):
                    raise ParthaError("input() takes an optional string prompt", expr.span)
                return STRING

        fn = self.functions.get(name)
        if fn is None:
            raise ParthaError(f"function '{name}' is not defined", expr.span)
        expr.call_kind = "extern" if fn.external else "function"
        if fn.variadic:
            if len(expr.args) < len(fn.params):
                raise ParthaError(f"function '{name}' needs at least {len(fn.params)} argument(s)", expr.span)
        elif len(expr.args) != len(fn.params):
            raise ParthaError(
                f"function '{name}' needs {len(fn.params)} argument(s), got {len(expr.args)}",
                expr.span,
            )
        for arg, arg_type, param in zip(expr.args, arg_types, fn.params):
            if not assignable(param.type, arg_type):
                raise ParthaError(
                    f"argument '{param.name}' needs {param.type}, not {arg_type}",
                    arg.span,
                )
        return fn.return_type

    def require_arity(self, expr: Call, expected: int) -> None:
        if len(expr.args) != expected:
            raise ParthaError(f"{expr.name}() needs {expected} argument(s)", expr.span)
