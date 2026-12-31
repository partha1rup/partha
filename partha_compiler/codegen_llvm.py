from __future__ import annotations

import dataclasses
import re

from .ast_nodes import *
from .semantic import SemanticResult, Symbol

LLVM_TYPES = {
    "int": "i64",
    "float": "double",
    "bool": "i1",
    "string": "ptr",
    "void": "void",
}

RUNTIME_DECLARATIONS = """
declare void @partha_print_int(i64)
declare void @partha_print_float(double)
declare void @partha_print_bool(i1)
declare void @partha_print_string(ptr)
declare void @partha_write_int(i64)
declare void @partha_write_float(double)
declare void @partha_write_bool(i1)
declare void @partha_write_string(ptr)
declare ptr @partha_str_concat(ptr, ptr)
declare ptr @partha_int_to_string(i64)
declare ptr @partha_float_to_string(double)
declare ptr @partha_bool_to_string(i1)
declare i64 @partha_string_length(ptr)
declare i64 @partha_string_compare(ptr, ptr)
declare i64 @partha_string_to_int(ptr)
declare double @partha_string_to_float(ptr)
declare ptr @partha_input_string(ptr)
declare i64 @partha_input_int(ptr)
declare double @partha_input_float(ptr)
declare i1 @partha_input_bool(ptr)
declare void @partha_panic_divide_by_zero()
declare void @partha_panic_index(i64, i64)
declare void @partha_panic_out_of_memory()
""".strip()


STRUCTS: dict[str, StructDecl] = {}


def llvm_type(type_: TypeRef) -> str:
    if type_.name == "list":
        return "{ ptr, i64 }"
    if type_.name in STRUCTS:
        return f"%struct.{type_.name}"
    return LLVM_TYPES[type_.name]


def type_alignment(type_: TypeRef) -> int:
    if type_.name == "bool":
        return 1
    if type_.name in STRUCTS:
        return max((type_alignment(f.type) for f in STRUCTS[type_.name].fields), default=1)
    return 8


def type_size(type_: TypeRef) -> int:
    if type_.name in STRUCTS:
        offset = 0
        for field_ in STRUCTS[type_.name].fields:
            alignment = type_alignment(field_.type)
            offset = (offset + alignment - 1) // alignment * alignment
            offset += type_size(field_.type)
        alignment = type_alignment(type_)
        return (offset + alignment - 1) // alignment * alignment
    return {"int": 8, "float": 8, "bool": 1, "string": 8, "list": 16}[type_.name]


def escape_llvm_string(text: str) -> tuple[str, int]:
    data = text.encode("utf-8") + b"\0"
    out = []
    for byte in data:
        if 32 <= byte <= 126 and byte not in {34, 92}:
            out.append(chr(byte))
        else:
            out.append(f"\\{byte:02X}")
    return "".join(out), len(data)


class LLVMCodeGenerator:
    """Typed AST -> LLVM IR for native and WebAssembly targets."""

    def __init__(self, result: SemanticResult, target: str = "native", module_name: str = "partha"):
        self.program = result.program
        self.symbols = result.symbols
        self.structs = result.structs
        STRUCTS.clear()
        STRUCTS.update(self.structs)
        self.target = target
        self.module_name = module_name
        self.functions = {fn.name: fn for fn in self.program.functions}
        self.string_constants: dict[str, str] = {}
        self.temp_id = 0
        self.label_id = 0
        self.lines: list[str] = []
        self.current_label = "entry"
        self.terminated = False
        self.allocas: dict[int, tuple[str, TypeRef]] = {}
        self.hidden_allocas: dict[int, str] = {}
        self.loop_stack: list[tuple[str, str]] = []
        self.return_type = TypeRef("void")

    def generate(self) -> str:
        function_ir: list[str] = []
        for fn in self.program.functions:
            function_ir.append(self.generate_function(fn))
        if "main" not in self.functions:
            function_ir.append(self.generate_top_level())
        function_ir.append(self.generate_allocator())
        if "main" in self.functions:
            function_ir.append(self.generate_main_wrapper())

        header = [f"; ModuleID = '{self.module_name}'", f'source_filename = "{self.module_name}"']
        if self.target == "wasm":
            header.append('target triple = "wasm32-unknown-unknown"')
        header.append("")
        for struct in self.structs.values():
            fields = ", ".join(llvm_type(f.type) for f in struct.fields)
            header.append(f"%struct.{struct.name} = type {{ {fields} }}")
        if self.structs:
            header.append("")
        header.append(RUNTIME_DECLARATIONS)
        header.append("")
        for name, text in self.string_constants.items():
            escaped, size = escape_llvm_string(text)
            header.append(f'@{name} = private unnamed_addr constant [{size} x i8] c"{escaped}"')
        if self.string_constants:
            header.append("")
        return "\n".join(header + function_ir) + "\n"

    # IR helpers --------------------------------------------------------------
    def fresh(self, prefix: str = "tmp") -> str:
        self.temp_id += 1
        return f"%{prefix}{self.temp_id}"

    def fresh_label(self, prefix: str) -> str:
        self.label_id += 1
        return f"{prefix}{self.label_id}"

    def emit(self, line: str = "") -> None:
        self.lines.append("  " + line if line else "")

    def label(self, name: str) -> None:
        if not self.terminated:
            self.emit(f"br label %{name}")
        self.lines.append(f"{name}:")
        self.current_label = name
        self.terminated = False

    def branch(self, target: str) -> None:
        if not self.terminated:
            self.emit(f"br label %{target}")
            self.terminated = True

    def intern_string(self, text: str) -> str:
        for name, value in self.string_constants.items():
            if value == text:
                return name
        name = f".str.{len(self.string_constants)}"
        self.string_constants[name] = text
        return name

    def string_ptr(self, text: str) -> str:
        return "@" + self.intern_string(text)

    def collect_hidden_slots(self, node, slots: dict[int, str]) -> None:
        if isinstance(node, (Repeat, ForEach)):
            slots[id(node)] = f"%hidden_{len(slots)}"
        if isinstance(node, Print) and getattr(node.value, "resolved_type", None) is not None:
            if node.value.resolved_type.name == "list":
                slots[id(node)] = f"%hidden_{len(slots)}"
        if dataclasses.is_dataclass(node):
            for field in dataclasses.fields(node):
                self.collect_hidden_slots(getattr(node, field.name), slots)
        elif isinstance(node, (list, tuple)):
            for item in node:
                self.collect_hidden_slots(item, slots)

    def begin_function(self, body: list, symbols: list[Symbol]) -> None:
        self.lines = []
        self.current_label = "entry"
        self.terminated = False
        self.allocas = {}
        self.hidden_allocas = {}
        self.loop_stack = []
        self.collect_hidden_slots(body, self.hidden_allocas)

    def emit_allocas(self, symbols: list[Symbol]) -> None:
        for symbol in symbols:
            ptr = f"%var_{symbol.id}"
            self.allocas[symbol.id] = (ptr, symbol.type)
            self.emit(f"{ptr} = alloca {llvm_type(symbol.type)}")
        for ptr in self.hidden_allocas.values():
            self.emit(f"{ptr} = alloca i64")

    def generate_function(self, fn: Function) -> str:
        if fn.external:
            params = [llvm_type(param.type) for param in fn.params]
            if fn.variadic:
                params.append("...")
            return f"declare {llvm_type(fn.return_type)} @{fn.name}({', '.join(params)})\n"
        self.return_type = fn.return_type
        symbols = self.symbols.get(fn.name, [])
        self.begin_function(fn.body, symbols)
        params = []
        for param in fn.params:
            params.append(f"{llvm_type(param.type)} %arg_{param.symbol_id}")
        signature = f"define {llvm_type(fn.return_type)} @partha_{fn.name}({', '.join(params)}) {{"
        self.lines.append(signature)
        self.lines.append("entry:")
        self.emit_allocas(symbols)
        for param in fn.params:
            ptr, _ = self.allocas[param.symbol_id]
            self.emit(f"store {llvm_type(param.type)} %arg_{param.symbol_id}, ptr {ptr}")
        self.generate_block(fn.body)
        if not self.terminated:
            if fn.return_type.name == "void":
                self.emit("ret void")
            elif fn.return_type.name == "float":
                self.emit("ret double 0.0")
            elif fn.return_type.name == "bool":
                self.emit("ret i1 false")
            elif fn.return_type.name == "string":
                self.emit(f"ret ptr {self.string_ptr('')}")
            elif fn.return_type.name == "list" or fn.return_type.name in self.structs:
                self.emit(f"ret {llvm_type(fn.return_type)} zeroinitializer")
            else:
                self.emit("ret i64 0")
        self.lines.append("}")
        self.lines.append("")
        return "\n".join(self.lines)

    def generate_top_level(self) -> str:
        self.return_type = TypeRef("void")
        symbols = self.symbols.get("__top__", [])
        self.begin_function(self.program.body, symbols)
        self.lines.append("define i32 @main() {")
        self.lines.append("entry:")
        self.emit_allocas(symbols)
        self.generate_block(self.program.body)
        if not self.terminated:
            self.emit("ret i32 0")
        self.lines.append("}")
        self.lines.append("")
        return "\n".join(self.lines)

    def generate_main_wrapper(self) -> str:
        fn = self.functions["main"]
        lines = ["define i32 @main() {", "entry:"]
        if fn.return_type.name == "int":
            lines.append("  %result = call i64 @partha_main()")
            lines.append("  %code = trunc i64 %result to i32")
            lines.append("  ret i32 %code")
        else:
            lines.append("  call void @partha_main()")
            lines.append("  ret i32 0")
        lines.append("}")
        lines.append("")
        return "\n".join(lines)

    def generate_allocator(self) -> str:
        return """
@partha_heap = internal global [16777216 x i8] zeroinitializer
@partha_heap_offset = internal global i64 0

define ptr @partha_alloc(i64 %size) {
entry:
  %aligned = add i64 %size, 7
  %masked = and i64 %aligned, -8
  %offset = load i64, ptr @partha_heap_offset
  %next = add i64 %offset, %masked
  %too_big = icmp ugt i64 %next, 16777216
  br i1 %too_big, label %oom, label %ok
oom:
  call void @partha_panic_out_of_memory()
  unreachable
ok:
  store i64 %next, ptr @partha_heap_offset
  %ptr = getelementptr inbounds [16777216 x i8], ptr @partha_heap, i64 0, i64 %offset
  ret ptr %ptr
}
""".strip() + "\n"

    # Statements --------------------------------------------------------------
    def generate_block(self, body: list) -> None:
        for stmt in body:
            if self.terminated:
                # Optimizer normally removes unreachable code. Start a dead
                # block rather than emitting instructions after a terminator.
                self.label(self.fresh_label("unreachable"))
            self.generate_stmt(stmt)

    def store_symbol(self, symbol_id: int, value: str, value_type: TypeRef) -> None:
        ptr, target_type = self.allocas[symbol_id]
        converted = self.convert(value, value_type, target_type)
        self.emit(f"store {llvm_type(target_type)} {converted}, ptr {ptr}")

    def generate_stmt(self, stmt) -> None:
        if isinstance(stmt, (VarDecl, Assign)):
            value, value_type = self.generate_expr(stmt.value)
            self.store_symbol(stmt.symbol_id, value, value_type)
            return
        if isinstance(stmt, MemberAssign):
            value, value_type = self.generate_expr(stmt.value)
            converted = self.convert(value, value_type, stmt.field_type)
            ptr, _ = self.allocas[stmt.symbol_id]
            current = self.fresh("struct_load")
            self.emit(f"{current} = load {llvm_type(stmt.struct_type)}, ptr {ptr}")
            updated = self.fresh("struct_update")
            self.emit(
                f"{updated} = insertvalue {llvm_type(stmt.struct_type)} {current}, "
                f"{llvm_type(stmt.field_type)} {converted}, {stmt.field_index}"
            )
            self.emit(f"store {llvm_type(stmt.struct_type)} {updated}, ptr {ptr}")
            return
        if isinstance(stmt, (Print, Heading, Text, Message)):
            value, value_type = self.generate_expr(stmt.value)
            self.print_value(value, value_type, stmt, newline=True)
            return
        if isinstance(stmt, ExprStmt):
            self.generate_expr(stmt.value)
            return
        if isinstance(stmt, Page):
            self.emit(f"call void @partha_print_string(ptr {self.string_ptr(stmt.title)})")
            return
        if isinstance(stmt, Link):
            url, _ = self.generate_expr(stmt.url)
            label_ptr = self.string_ptr(stmt.label + ": ")
            joined = self.fresh("link")
            self.emit(f"{joined} = call ptr @partha_str_concat(ptr {label_ptr}, ptr {url})")
            self.emit(f"call void @partha_print_string(ptr {joined})")
            return
        if isinstance(stmt, Section):
            self.emit(f"call void @partha_print_string(ptr {self.string_ptr(stmt.title)})")
            return
        if isinstance(stmt, Card):
            text = f"{stmt.title} - {stmt.price}: {stmt.description}" if stmt.price else f"{stmt.title}: {stmt.description}"
            self.emit(f"call void @partha_print_string(ptr {self.string_ptr(text)})")
            return
        if isinstance(stmt, Badge):
            self.emit(f"call void @partha_print_string(ptr {self.string_ptr(stmt.text)})")
            return
        if isinstance(stmt, Analytics):
            return
        if isinstance(stmt, Step):
            self.emit(f"call void @partha_print_string(ptr {self.string_ptr(stmt.title + ': ' + stmt.description)})")
            return
        if isinstance(stmt, Form):
            self.emit(f"call void @partha_print_string(ptr {self.string_ptr(stmt.title)})")
            for form_field in stmt.fields:
                self.emit(f"call void @partha_print_string(ptr {self.string_ptr(form_field.label)})")
            self.emit(f"call void @partha_print_string(ptr {self.string_ptr('[Button] ' + stmt.submit_label)})")
            return
        if isinstance(stmt, Button):
            # Native/WASM console targets announce UI controls. The web
            # backend turns the same AST node into a real clickable button.
            self.emit(f"call void @partha_print_string(ptr {self.string_ptr('[Button] ' + stmt.label)})")
            return
        if isinstance(stmt, If):
            condition, _ = self.generate_expr(stmt.condition)
            then_label = self.fresh_label("if_then")
            else_label = self.fresh_label("if_else")
            merge_label = self.fresh_label("if_merge")
            self.emit(f"br i1 {condition}, label %{then_label}, label %{else_label}")
            self.terminated = True
            self.label(then_label)
            self.generate_block(stmt.then_body)
            self.branch(merge_label)
            self.label(else_label)
            self.generate_block(stmt.else_body)
            self.branch(merge_label)
            self.label(merge_label)
            return
        if isinstance(stmt, While):
            cond_label = self.fresh_label("while_cond")
            body_label = self.fresh_label("while_body")
            end_label = self.fresh_label("while_end")
            self.branch(cond_label)
            self.label(cond_label)
            condition, _ = self.generate_expr(stmt.condition)
            self.emit(f"br i1 {condition}, label %{body_label}, label %{end_label}")
            self.terminated = True
            self.label(body_label)
            self.loop_stack.append((end_label, cond_label))
            self.generate_block(stmt.body)
            self.loop_stack.pop()
            self.branch(cond_label)
            self.label(end_label)
            return
        if isinstance(stmt, Repeat):
            count, _ = self.generate_expr(stmt.count)
            slot = self.hidden_allocas[id(stmt)]
            self.emit(f"store i64 0, ptr {slot}")
            cond_label = self.fresh_label("repeat_cond")
            body_label = self.fresh_label("repeat_body")
            inc_label = self.fresh_label("repeat_inc")
            end_label = self.fresh_label("repeat_end")
            self.branch(cond_label)
            self.label(cond_label)
            current = self.fresh("repeat_i")
            self.emit(f"{current} = load i64, ptr {slot}")
            keep_going = self.fresh("repeat_more")
            self.emit(f"{keep_going} = icmp slt i64 {current}, {count}")
            self.emit(f"br i1 {keep_going}, label %{body_label}, label %{end_label}")
            self.terminated = True
            self.label(body_label)
            self.loop_stack.append((end_label, inc_label))
            self.generate_block(stmt.body)
            self.loop_stack.pop()
            self.branch(inc_label)
            self.label(inc_label)
            current2 = self.fresh("repeat_i")
            self.emit(f"{current2} = load i64, ptr {slot}")
            next_value = self.fresh("repeat_next")
            self.emit(f"{next_value} = add i64 {current2}, 1")
            self.emit(f"store i64 {next_value}, ptr {slot}")
            self.branch(cond_label)
            self.label(end_label)
            return
        if isinstance(stmt, ForRange):
            start, _ = self.generate_expr(stmt.start)
            end, _ = self.generate_expr(stmt.end)
            self.store_symbol(stmt.symbol_id, start, TypeRef("int"))
            cond_label = self.fresh_label("for_cond")
            body_label = self.fresh_label("for_body")
            inc_label = self.fresh_label("for_inc")
            end_label = self.fresh_label("for_end")
            self.branch(cond_label)
            self.label(cond_label)
            ptr, _ = self.allocas[stmt.symbol_id]
            current = self.fresh("for_i")
            self.emit(f"{current} = load i64, ptr {ptr}")
            keep_going = self.fresh("for_more")
            self.emit(f"{keep_going} = icmp sle i64 {current}, {end}")
            self.emit(f"br i1 {keep_going}, label %{body_label}, label %{end_label}")
            self.terminated = True
            self.label(body_label)
            self.loop_stack.append((end_label, inc_label))
            self.generate_block(stmt.body)
            self.loop_stack.pop()
            self.branch(inc_label)
            self.label(inc_label)
            current2 = self.fresh("for_i")
            self.emit(f"{current2} = load i64, ptr {ptr}")
            next_value = self.fresh("for_next")
            self.emit(f"{next_value} = add i64 {current2}, 1")
            self.emit(f"store i64 {next_value}, ptr {ptr}")
            self.branch(cond_label)
            self.label(end_label)
            return
        if isinstance(stmt, ForEach):
            iterable, iterable_type = self.generate_expr(stmt.iterable)
            data_ptr = self.fresh("list_data")
            length = self.fresh("list_len")
            self.emit(f"{data_ptr} = extractvalue {{ ptr, i64 }} {iterable}, 0")
            self.emit(f"{length} = extractvalue {{ ptr, i64 }} {iterable}, 1")
            slot = self.hidden_allocas[id(stmt)]
            self.emit(f"store i64 0, ptr {slot}")
            cond_label = self.fresh_label("each_cond")
            body_label = self.fresh_label("each_body")
            inc_label = self.fresh_label("each_inc")
            end_label = self.fresh_label("each_end")
            self.branch(cond_label)
            self.label(cond_label)
            index = self.fresh("each_i")
            self.emit(f"{index} = load i64, ptr {slot}")
            keep_going = self.fresh("each_more")
            self.emit(f"{keep_going} = icmp slt i64 {index}, {length}")
            self.emit(f"br i1 {keep_going}, label %{body_label}, label %{end_label}")
            self.terminated = True
            self.label(body_label)
            elem_ptr = self.fresh("each_ptr")
            self.emit(f"{elem_ptr} = getelementptr {llvm_type(stmt.item_type)}, ptr {data_ptr}, i64 {index}")
            item = self.fresh("each_item")
            self.emit(f"{item} = load {llvm_type(stmt.item_type)}, ptr {elem_ptr}")
            self.store_symbol(stmt.symbol_id, item, stmt.item_type)
            self.loop_stack.append((end_label, inc_label))
            self.generate_block(stmt.body)
            self.loop_stack.pop()
            self.branch(inc_label)
            self.label(inc_label)
            index2 = self.fresh("each_i")
            self.emit(f"{index2} = load i64, ptr {slot}")
            next_index = self.fresh("each_next")
            self.emit(f"{next_index} = add i64 {index2}, 1")
            self.emit(f"store i64 {next_index}, ptr {slot}")
            self.branch(cond_label)
            self.label(end_label)
            return
        if isinstance(stmt, Return):
            if stmt.value is None:
                self.emit("ret void")
            else:
                value, value_type = self.generate_expr(stmt.value)
                converted = self.convert(value, value_type, self.return_type)
                self.emit(f"ret {llvm_type(self.return_type)} {converted}")
            self.terminated = True
            return
        if isinstance(stmt, Break):
            self.branch(self.loop_stack[-1][0])
            return
        if isinstance(stmt, Continue):
            self.branch(self.loop_stack[-1][1])
            return
        raise ValueError(f"unsupported statement {type(stmt).__name__}")

    def print_value(self, value: str, value_type: TypeRef, node=None, newline: bool = True) -> None:
        prefix = "partha_print" if newline else "partha_write"
        if value_type.name in self.structs:
            struct = self.structs[value_type.name]
            self.emit(f"call void @partha_write_string(ptr {self.string_ptr(struct.name + '(')})")
            for i, field_ in enumerate(struct.fields):
                if i:
                    self.emit(f"call void @partha_write_string(ptr {self.string_ptr(', ')})")
                self.emit(f"call void @partha_write_string(ptr {self.string_ptr(field_.name + '=')})")
                field_value = self.fresh("field")
                self.emit(f"{field_value} = extractvalue {llvm_type(value_type)} {value}, {i}")
                self.print_value(field_value, field_.type, None, newline=False)
            ending = ")" + (chr(10) if newline else "")
            self.emit(f"call void @partha_write_string(ptr {self.string_ptr(ending)})")
            return
        if value_type.name == "list":
            # Lists print as [item, item]. A hidden slot is allocated for
            # Print statements; nested list printing reuses a fresh slot
            # allocated in the current block (correct, if less optimal).
            slot = self.hidden_allocas.get(id(node)) if node is not None else None
            if slot is None:
                slot = self.fresh("list_slot")
                self.emit(f"{slot} = alloca i64")
            data_ptr = self.fresh("print_data")
            length = self.fresh("print_len")
            self.emit(f"{data_ptr} = extractvalue {{ ptr, i64 }} {value}, 0")
            self.emit(f"{length} = extractvalue {{ ptr, i64 }} {value}, 1")
            self.emit(f"call void @partha_write_string(ptr {self.string_ptr('[')})")
            self.emit(f"store i64 0, ptr {slot}")
            cond_label = self.fresh_label("print_cond")
            body_label = self.fresh_label("print_body")
            inc_label = self.fresh_label("print_inc")
            end_label = self.fresh_label("print_end")
            self.branch(cond_label)
            self.label(cond_label)
            index = self.fresh("print_i")
            self.emit(f"{index} = load i64, ptr {slot}")
            more = self.fresh("print_more")
            self.emit(f"{more} = icmp slt i64 {index}, {length}")
            self.emit(f"br i1 {more}, label %{body_label}, label %{end_label}")
            self.terminated = True
            self.label(body_label)
            item_type = value_type.args[0]
            elem_ptr = self.fresh("print_ptr")
            self.emit(f"{elem_ptr} = getelementptr {llvm_type(item_type)}, ptr {data_ptr}, i64 {index}")
            item = self.fresh("print_item")
            self.emit(f"{item} = load {llvm_type(item_type)}, ptr {elem_ptr}")
            self.print_value(item, item_type, None, newline=False)
            # Separator when this is not the last item.
            next_index = self.fresh("print_next")
            self.emit(f"{next_index} = add i64 {index}, 1")
            has_next = self.fresh("print_has_next")
            self.emit(f"{has_next} = icmp slt i64 {next_index}, {length}")
            sep_label = self.fresh_label("print_sep")
            self.emit(f"br i1 {has_next}, label %{sep_label}, label %{inc_label}")
            self.terminated = True
            self.label(sep_label)
            self.emit(f"call void @partha_write_string(ptr {self.string_ptr(', ')})")
            self.branch(inc_label)
            self.label(inc_label)
            index2 = self.fresh("print_i")
            self.emit(f"{index2} = load i64, ptr {slot}")
            incremented = self.fresh("print_inc_val")
            self.emit(f"{incremented} = add i64 {index2}, 1")
            self.emit(f"store i64 {incremented}, ptr {slot}")
            self.branch(cond_label)
            self.label(end_label)
            closing = "]\\n" if newline else "]"
            # Use a real newline character in the constant.
            self.emit(f"call void @partha_write_string(ptr {self.string_ptr(']' + chr(10) if newline else ']')})")
            return
        helper = {
            "int": f"{prefix}_int",
            "float": f"{prefix}_float",
            "bool": f"{prefix}_bool",
            "string": f"{prefix}_string",
        }[value_type.name]
        self.emit(f"call void @{helper}({llvm_type(value_type)} {value})")

    # Expressions -------------------------------------------------------------
    def convert(self, value: str, from_type: TypeRef, to_type: TypeRef) -> str:
        if from_type.name == to_type.name:
            return value
        result = self.fresh("conv")
        if from_type.name == "int" and to_type.name == "float":
            self.emit(f"{result} = sitofp i64 {value} to double")
        elif from_type.name == "float" and to_type.name == "int":
            self.emit(f"{result} = fptosi double {value} to i64")
        elif from_type.name == "bool" and to_type.name == "int":
            self.emit(f"{result} = zext i1 {value} to i64")
        elif from_type.name == "bool" and to_type.name == "float":
            as_int = self.fresh("conv")
            self.emit(f"{as_int} = zext i1 {value} to i64")
            self.emit(f"{result} = sitofp i64 {as_int} to double")
        elif from_type.name == "int" and to_type.name == "bool":
            self.emit(f"{result} = icmp ne i64 {value}, 0")
        else:
            return value
        return result

    def generate_expr(self, expr) -> tuple[str, TypeRef]:
        if isinstance(expr, Literal):
            if expr.literal_type == "int":
                return str(expr.value), TypeRef("int")
            if expr.literal_type == "float":
                text = repr(float(expr.value))
                if "e" not in text and "." not in text:
                    text += ".0"
                return text, TypeRef("float")
            if expr.literal_type == "bool":
                return "true" if expr.value else "false", TypeRef("bool")
            return self.string_ptr(str(expr.value)), TypeRef("string")

        if isinstance(expr, Variable):
            ptr, type_ = self.allocas[expr.symbol_id]
            result = self.fresh("load")
            self.emit(f"{result} = load {llvm_type(type_)}, ptr {ptr}")
            return result, type_

        if isinstance(expr, InputExpr):
            prompt = self.string_ptr(expr.prompt)
            helper = {
                "string": "partha_input_string",
                "int": "partha_input_int",
                "float": "partha_input_float",
                "bool": "partha_input_bool",
            }[expr.input_type]
            result = self.fresh("input")
            self.emit(f"{result} = call {llvm_type(TypeRef(expr.input_type))} @{helper}(ptr {prompt})")
            return result, TypeRef(expr.input_type)

        if isinstance(expr, ToString):
            value, value_type = self.generate_expr(expr.operand)
            return self.to_string(value, value_type), TypeRef("string")

        if isinstance(expr, ListLiteral):
            list_type = expr.resolved_type
            item_type = list_type.args[0]
            size = max(1, len(expr.items) * type_size(item_type))
            data_ptr = self.fresh("list_alloc")
            self.emit(f"{data_ptr} = call ptr @partha_alloc(i64 {size})")
            for i, item in enumerate(expr.items):
                item_value, item_value_type = self.generate_expr(item)
                converted = self.convert(item_value, item_value_type, item_type)
                elem_ptr = self.fresh("list_elem")
                self.emit(f"{elem_ptr} = getelementptr {llvm_type(item_type)}, ptr {data_ptr}, i64 {i}")
                self.emit(f"store {llvm_type(item_type)} {converted}, ptr {elem_ptr}")
            partial = self.fresh("list_partial")
            self.emit(f"{partial} = insertvalue {{ ptr, i64 }} undef, ptr {data_ptr}, 0")
            result = self.fresh("list")
            self.emit(f"{result} = insertvalue {{ ptr, i64 }} {partial}, i64 {len(expr.items)}, 1")
            return result, list_type

        if isinstance(expr, Member):
            target, target_type = self.generate_expr(expr.target)
            result = self.fresh("member")
            self.emit(f"{result} = extractvalue {llvm_type(target_type)} {target}, {expr.field_index}")
            return result, expr.resolved_type

        if isinstance(expr, Index):
            target, target_type = self.generate_expr(expr.target)
            index, _ = self.generate_expr(expr.index)
            data_ptr = self.fresh("index_data")
            length = self.fresh("index_len")
            self.emit(f"{data_ptr} = extractvalue {{ ptr, i64 }} {target}, 0")
            self.emit(f"{length} = extractvalue {{ ptr, i64 }} {target}, 1")
            too_small = self.fresh("index_small")
            too_big = self.fresh("index_big")
            bad = self.fresh("index_bad")
            self.emit(f"{too_small} = icmp slt i64 {index}, 0")
            self.emit(f"{too_big} = icmp sge i64 {index}, {length}")
            self.emit(f"{bad} = or i1 {too_small}, {too_big}")
            panic_label = self.fresh_label("index_panic")
            ok_label = self.fresh_label("index_ok")
            self.emit(f"br i1 {bad}, label %{panic_label}, label %{ok_label}")
            self.terminated = True
            self.label(panic_label)
            self.emit(f"call void @partha_panic_index(i64 {index}, i64 {length})")
            self.emit("unreachable")
            self.terminated = True
            self.label(ok_label)
            item_type = target_type.args[0]
            elem_ptr = self.fresh("index_ptr")
            self.emit(f"{elem_ptr} = getelementptr {llvm_type(item_type)}, ptr {data_ptr}, i64 {index}")
            result = self.fresh("index_value")
            self.emit(f"{result} = load {llvm_type(item_type)}, ptr {elem_ptr}")
            return result, item_type

        if isinstance(expr, Unary):
            value, value_type = self.generate_expr(expr.operand)
            result = self.fresh("unary")
            if expr.op == "not":
                self.emit(f"{result} = xor i1 {value}, true")
                return result, TypeRef("bool")
            if value_type.name == "float":
                self.emit(f"{result} = fneg double {value}")
            else:
                self.emit(f"{result} = sub i64 0, {value}")
            return result, value_type

        if isinstance(expr, Binary):
            return self.generate_binary(expr)

        if isinstance(expr, Call):
            return self.generate_call(expr)

        raise ValueError(f"unsupported expression {type(expr).__name__}")

    def to_string(self, value: str, value_type: TypeRef) -> str:
        if value_type.name == "string":
            return value
        helper = {
            "int": "partha_int_to_string",
            "float": "partha_float_to_string",
            "bool": "partha_bool_to_string",
        }[value_type.name]
        result = self.fresh("text")
        self.emit(f"{result} = call ptr @{helper}({llvm_type(value_type)} {value})")
        return result

    def generate_binary(self, expr: Binary) -> tuple[str, TypeRef]:
        if expr.op in {"and", "or"}:
            left, _ = self.generate_expr(expr.left)
            previous_label = self.current_label
            rhs_label = self.fresh_label("logic_rhs")
            short_label = self.fresh_label("logic_short")
            merge_label = self.fresh_label("logic_merge")
            if expr.op == "and":
                self.emit(f"br i1 {left}, label %{rhs_label}, label %{short_label}")
                short_value = "false"
            else:
                self.emit(f"br i1 {left}, label %{short_label}, label %{rhs_label}")
                short_value = "true"
            self.terminated = True
            self.label(rhs_label)
            right, _ = self.generate_expr(expr.right)
            rhs_end = self.current_label
            self.branch(merge_label)
            self.label(short_label)
            self.branch(merge_label)
            self.label(merge_label)
            result = self.fresh("logic")
            self.emit(
                f"{result} = phi i1 [{short_value}, %{short_label}], [{right}, %{rhs_end}]"
            )
            return result, TypeRef("bool")

        left, left_type = self.generate_expr(expr.left)
        right, right_type = self.generate_expr(expr.right)

        if expr.op == "+" and left_type.name == right_type.name == "string":
            result = self.fresh("concat")
            self.emit(f"{result} = call ptr @partha_str_concat(ptr {left}, ptr {right})")
            return result, TypeRef("string")

        if expr.op in {"==", "!=", "<", ">", "<=", ">="}:
            result = self.fresh("cmp")
            if left_type.name == right_type.name == "string":
                compared = self.fresh("strcmp")
                self.emit(f"{compared} = call i64 @partha_string_compare(ptr {left}, ptr {right})")
                predicate = {"==": "eq", "!=": "ne", "<": "slt", ">": "sgt", "<=": "sle", ">=": "sge"}[expr.op]
                self.emit(f"{result} = icmp {predicate} i64 {compared}, 0")
            elif left_type.name == right_type.name == "bool":
                predicate = "eq" if expr.op == "==" else "ne"
                self.emit(f"{result} = icmp {predicate} i1 {left}, {right}")
            elif "float" in {left_type.name, right_type.name}:
                left = self.convert(left, left_type, TypeRef("float"))
                right = self.convert(right, right_type, TypeRef("float"))
                predicate = {"==": "oeq", "!=": "one", "<": "olt", ">": "ogt", "<=": "ole", ">=": "oge"}[expr.op]
                self.emit(f"{result} = fcmp {predicate} double {left}, {right}")
            else:
                predicate = {"==": "eq", "!=": "ne", "<": "slt", ">": "sgt", "<=": "sle", ">=": "sge"}[expr.op]
                self.emit(f"{result} = icmp {predicate} i64 {left}, {right}")
            return result, TypeRef("bool")

        # Arithmetic.
        result_type = expr.resolved_type
        if expr.op == "%":
            self.check_nonzero(right, TypeRef("int"))
            result = self.fresh("rem")
            self.emit(f"{result} = srem i64 {left}, {right}")
            return result, TypeRef("int")
        if result_type.name == "float":
            left = self.convert(left, left_type, TypeRef("float"))
            right = self.convert(right, right_type, TypeRef("float"))
            if expr.op == "/":
                self.check_nonzero(right, TypeRef("float"))
            instruction = {"+" : "fadd", "-": "fsub", "*": "fmul", "/": "fdiv"}[expr.op]
            result = self.fresh("arith")
            self.emit(f"{result} = {instruction} double {left}, {right}")
            return result, TypeRef("float")
        instruction = {"+" : "add", "-": "sub", "*": "mul"}[expr.op]
        result = self.fresh("arith")
        self.emit(f"{result} = {instruction} i64 {left}, {right}")
        return result, TypeRef("int")

    def check_nonzero(self, value: str, value_type: TypeRef) -> None:
        is_zero = self.fresh("is_zero")
        if value_type.name == "float":
            self.emit(f"{is_zero} = fcmp oeq double {value}, 0.0")
        else:
            self.emit(f"{is_zero} = icmp eq i64 {value}, 0")
        panic_label = self.fresh_label("div_panic")
        ok_label = self.fresh_label("div_ok")
        self.emit(f"br i1 {is_zero}, label %{panic_label}, label %{ok_label}")
        self.terminated = True
        self.label(panic_label)
        self.emit("call void @partha_panic_divide_by_zero()")
        self.emit("unreachable")
        self.terminated = True
        self.label(ok_label)

    def generate_call(self, expr: Call) -> tuple[str, TypeRef]:
        if expr.call_kind == "constructor":
            struct = self.structs[expr.name]
            result = "undef"
            for i, field_ in enumerate(struct.fields):
                if i < len(expr.args):
                    value, value_type = self.generate_expr(expr.args[i])
                else:
                    value, value_type = self.generate_expr(field_.default)
                converted = self.convert(value, value_type, field_.type)
                next_result = self.fresh("struct")
                self.emit(
                    f"{next_result} = insertvalue {llvm_type(TypeRef(struct.name))} {result}, "
                    f"{llvm_type(field_.type)} {converted}, {i}"
                )
                result = next_result
            return result, TypeRef(struct.name)
        if expr.builtin:
            return self.generate_builtin(expr)
        fn = self.functions[expr.name]
        args = []
        for i, arg in enumerate(expr.args):
            value, value_type = self.generate_expr(arg)
            if i < len(fn.params):
                converted = self.convert(value, value_type, fn.params[i].type)
                args.append(f"{llvm_type(fn.params[i].type)} {converted}")
            else:
                args.append(f"{llvm_type(value_type)} {value}")
        callee = fn.name if fn.external else f"partha_{fn.name}"
        if fn.return_type.name == "void":
            self.emit(f"call void @{callee}({', '.join(args)})")
            return "0", TypeRef("void")
        result = self.fresh("call")
        self.emit(f"{result} = call {llvm_type(fn.return_type)} @{callee}({', '.join(args)})")
        return result, fn.return_type

    def generate_builtin(self, expr: Call) -> tuple[str, TypeRef]:
        name = expr.name
        if name in {"print", "show"}:
            value, value_type = self.generate_expr(expr.args[0])
            self.print_value(value, value_type, expr, newline=True)
            return "0", TypeRef("void")
        if name == "input":
            prompt = self.string_ptr("")
            if expr.args:
                prompt, _ = self.generate_expr(expr.args[0])
            result = self.fresh("input")
            self.emit(f"{result} = call ptr @partha_input_string(ptr {prompt})")
            return result, TypeRef("string")

        value, value_type = self.generate_expr(expr.args[0])
        if name == "len":
            if value_type.name == "string":
                result = self.fresh("len")
                self.emit(f"{result} = call i64 @partha_string_length(ptr {value})")
                return result, TypeRef("int")
            result = self.fresh("len")
            self.emit(f"{result} = extractvalue {{ ptr, i64 }} {value}, 1")
            return result, TypeRef("int")
        if name == "str":
            return self.to_string(value, value_type), TypeRef("string")
        if name == "int":
            if value_type.name == "string":
                result = self.fresh("to_int")
                self.emit(f"{result} = call i64 @partha_string_to_int(ptr {value})")
                return result, TypeRef("int")
            return self.convert(value, value_type, TypeRef("int")), TypeRef("int")
        if name == "float":
            if value_type.name == "string":
                result = self.fresh("to_float")
                self.emit(f"{result} = call double @partha_string_to_float(ptr {value})")
                return result, TypeRef("float")
            return self.convert(value, value_type, TypeRef("float")), TypeRef("float")
        if name == "abs":
            result = self.fresh("abs")
            if value_type.name == "float":
                negative = self.fresh("abs_neg")
                self.emit(f"{negative} = fcmp olt double {value}, 0.0")
                negated = self.fresh("abs_val")
                self.emit(f"{negated} = fneg double {value}")
                self.emit(f"{result} = select i1 {negative}, double {negated}, double {value}")
            else:
                negative = self.fresh("abs_neg")
                self.emit(f"{negative} = icmp slt i64 {value}, 0")
                negated = self.fresh("abs_val")
                self.emit(f"{negated} = sub i64 0, {value}")
                self.emit(f"{result} = select i1 {negative}, i64 {negated}, i64 {value}")
            return result, value_type
        if name in {"min", "max"}:
            other, other_type = self.generate_expr(expr.args[1])
            result_type = expr.resolved_type
            left = self.convert(value, value_type, result_type)
            right = self.convert(other, other_type, result_type)
            condition = self.fresh("minmax_cmp")
            if result_type.name == "float":
                predicate = "olt" if name == "min" else "ogt"
                self.emit(f"{condition} = fcmp {predicate} double {left}, {right}")
            else:
                predicate = "slt" if name == "min" else "sgt"
                self.emit(f"{condition} = icmp {predicate} i64 {left}, {right}")
            result = self.fresh("minmax")
            self.emit(
                f"{result} = select i1 {condition}, {llvm_type(result_type)} {left}, {llvm_type(result_type)} {right}"
            )
            return result, result_type
        raise ValueError(f"unknown builtin {name}")
