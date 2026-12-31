from __future__ import annotations

import copy
import math

from .ast_nodes import *


class Optimizer:
    """Safe AST optimization passes run before LLVM code generation.

    Passes: constant folding, constant propagation for const values,
    algebraic simplification, dead-branch elimination, unreachable-code
    removal, and removal of pure expression statements. LLVM then runs its
    own instruction-level passes through clang at the selected -O level.
    """

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.changes = 0

    def optimize(self, program: Program) -> Program:
        if not self.enabled:
            return program
        for fn in program.functions:
            fn.body = self.optimize_block(fn.body, {})
        program.body = self.optimize_block(program.body, {})
        return program

    def optimize_block(self, body: list, constants: dict[str, Literal]) -> list:
        result: list = []
        env = dict(constants)
        for stmt in body:
            optimized = self.optimize_stmt(stmt, env)
            if optimized is None:
                continue
            if isinstance(optimized, list):
                result.extend(optimized)
                # A spliced branch may assign values; stop propagating.
                env.clear()
            else:
                result.append(optimized)
                if isinstance(optimized, VarDecl) and optimized.constant and isinstance(optimized.value, Literal):
                    env[optimized.name] = optimized.value
                elif isinstance(optimized, Assign):
                    env.pop(optimized.name, None)
            if result and isinstance(result[-1], (Return, Break, Continue)):
                # Everything after a terminator in this block is unreachable.
                if len(body) > len(result):
                    self.changes += 1
                break
        return result

    def optimize_stmt(self, stmt, env: dict[str, Literal]):
        if isinstance(stmt, VarDecl):
            stmt.value = self.optimize_expr(stmt.value, env)
            return stmt
        if isinstance(stmt, Assign):
            stmt.value = self.optimize_expr(stmt.value, env)
            return stmt
        if isinstance(stmt, MemberAssign):
            stmt.value = self.optimize_expr(stmt.value, env)
            return stmt
        if isinstance(stmt, (Print, Heading, Text, Message)):
            stmt.value = self.optimize_expr(stmt.value, env)
            return stmt
        if isinstance(stmt, ExprStmt):
            stmt.value = self.optimize_expr(stmt.value, env)
            if self.is_pure(stmt.value):
                self.changes += 1
                return None
            return stmt
        if isinstance(stmt, If):
            stmt.condition = self.optimize_expr(stmt.condition, env)
            stmt.then_body = self.optimize_block(stmt.then_body, env)
            stmt.else_body = self.optimize_block(stmt.else_body, env)
            if isinstance(stmt.condition, Literal) and stmt.condition.literal_type == "bool":
                self.changes += 1
                return stmt.then_body if stmt.condition.value else stmt.else_body
            return stmt
        if isinstance(stmt, While):
            stmt.condition = self.optimize_expr(stmt.condition, env)
            stmt.body = self.optimize_block(stmt.body, {})
            if isinstance(stmt.condition, Literal) and stmt.condition.value is False:
                self.changes += 1
                return None
            return stmt
        if isinstance(stmt, Repeat):
            stmt.count = self.optimize_expr(stmt.count, env)
            stmt.body = self.optimize_block(stmt.body, {})
            if isinstance(stmt.count, Literal) and isinstance(stmt.count.value, int) and stmt.count.value <= 0:
                self.changes += 1
                return None
            return stmt
        if isinstance(stmt, ForRange):
            stmt.start = self.optimize_expr(stmt.start, env)
            stmt.end = self.optimize_expr(stmt.end, env)
            stmt.body = self.optimize_block(stmt.body, {})
            return stmt
        if isinstance(stmt, ForEach):
            stmt.iterable = self.optimize_expr(stmt.iterable, env)
            stmt.body = self.optimize_block(stmt.body, {})
            return stmt
        if isinstance(stmt, Return):
            if stmt.value is not None:
                stmt.value = self.optimize_expr(stmt.value, env)
            return stmt
        if isinstance(stmt, Link):
            stmt.url = self.optimize_expr(stmt.url, env)
            return stmt
        if isinstance(stmt, Button):
            stmt.actions = self.optimize_block(stmt.actions, env)
            return stmt
        return stmt

    def optimize_expr(self, expr, env: dict[str, Literal]):
        if isinstance(expr, Variable) and expr.name in env:
            self.changes += 1
            replacement = copy.deepcopy(env[expr.name])
            replacement.span = expr.span
            replacement.resolved_type = expr.resolved_type
            return replacement
        if isinstance(expr, Binary):
            # Short-circuit identities preserve semantics, including calls
            # on the side that would never execute.
            left = self.optimize_expr(expr.left, env)
            if expr.op == "and" and isinstance(left, Literal) and left.value is False:
                self.changes += 1
                return self.literal(False, "bool", expr)
            if expr.op == "or" and isinstance(left, Literal) and left.value is True:
                self.changes += 1
                return self.literal(True, "bool", expr)
            right = self.optimize_expr(expr.right, env)
            expr.left, expr.right = left, right
            folded = self.fold_binary(expr)
            if folded is not None:
                self.changes += 1
                return folded
            simplified = self.simplify_binary(expr)
            if simplified is not None:
                self.changes += 1
                return simplified
            return expr
        if isinstance(expr, Unary):
            expr.operand = self.optimize_expr(expr.operand, env)
            if isinstance(expr.operand, Literal):
                if expr.op == "not" and isinstance(expr.operand.value, bool):
                    self.changes += 1
                    return self.literal(not expr.operand.value, "bool", expr)
                if expr.op == "-" and isinstance(expr.operand.value, (int, float)):
                    self.changes += 1
                    value = -expr.operand.value
                    return self.literal(value, "float" if isinstance(value, float) else "int", expr)
            if isinstance(expr.operand, Unary) and expr.operand.op == expr.op and expr.op in {"not", "-"}:
                self.changes += 1
                return expr.operand.operand
            return expr
        if isinstance(expr, Call):
            expr.args = [self.optimize_expr(arg, env) for arg in expr.args]
            if expr.builtin and expr.args and all(isinstance(a, Literal) for a in expr.args):
                folded = self.fold_builtin(expr)
                if folded is not None:
                    self.changes += 1
                    return folded
            return expr
        if isinstance(expr, ListLiteral):
            expr.items = [self.optimize_expr(item, env) for item in expr.items]
            return expr
        if isinstance(expr, Member):
            expr.target = self.optimize_expr(expr.target, env)
            return expr
        if isinstance(expr, Index):
            expr.target = self.optimize_expr(expr.target, env)
            expr.index = self.optimize_expr(expr.index, env)
            if isinstance(expr.target, ListLiteral) and isinstance(expr.index, Literal):
                idx = expr.index.value
                if isinstance(idx, int) and 0 <= idx < len(expr.target.items):
                    if isinstance(expr.target.items[idx], Literal):
                        self.changes += 1
                        return copy.deepcopy(expr.target.items[idx])
            return expr
        if isinstance(expr, ToString):
            expr.operand = self.optimize_expr(expr.operand, env)
            if isinstance(expr.operand, Literal):
                self.changes += 1
                return self.literal(self.to_text(expr.operand.value), "string", expr)
            return expr
        return expr

    def literal(self, value, literal_type: str, source) -> Literal:
        node = Literal(value=value, literal_type=literal_type, span=source.span)
        node.resolved_type = TypeRef(literal_type)
        return node

    def to_text(self, value) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, float):
            return ("%g" % value)
        return str(value)

    def fold_binary(self, expr: Binary):
        if not isinstance(expr.left, Literal) or not isinstance(expr.right, Literal):
            return None
        a, b = expr.left.value, expr.right.value
        try:
            if expr.op == "+" and isinstance(a, str) and isinstance(b, str):
                return self.literal(a + b, "string", expr)
            if expr.op in {"and", "or"} and isinstance(a, bool) and isinstance(b, bool):
                return self.literal(a and b if expr.op == "and" else a or b, "bool", expr)
            if expr.op in {"==", "!=", "<", ">", "<=", ">="}:
                value = {
                    "==": a == b, "!=": a != b, "<": a < b,
                    ">": a > b, "<=": a <= b, ">=": a >= b,
                }[expr.op]
                return self.literal(value, "bool", expr)
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
                if expr.op == "+":
                    value = a + b
                elif expr.op == "-":
                    value = a - b
                elif expr.op == "*":
                    value = a * b
                elif expr.op == "/":
                    if b == 0:
                        return None  # keep the runtime diagnostic
                    value = a / b
                elif expr.op == "%":
                    if b == 0:
                        return None
                    value = a % b
                else:
                    return None
                if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
                    return None
                return self.literal(value, "float" if isinstance(value, float) else "int", expr)
        except Exception:
            return None
        return None

    def simplify_binary(self, expr: Binary):
        left, right = expr.left, expr.right
        if expr.op == "+" and isinstance(right, Literal) and right.value == 0:
            return left
        if expr.op == "+" and isinstance(left, Literal) and left.value == 0:
            return right
        if expr.op == "-" and isinstance(right, Literal) and right.value == 0:
            return left
        if expr.op == "*" and isinstance(right, Literal) and right.value == 1:
            return left
        if expr.op == "*" and isinstance(left, Literal) and left.value == 1:
            return right
        if expr.op == "*" and isinstance(right, Literal) and right.value == 0 and self.is_pure(left):
            return self.literal(0, "int", expr)
        if expr.op == "*" and isinstance(left, Literal) and left.value == 0 and self.is_pure(right):
            return self.literal(0, "int", expr)
        if expr.op == "and" and isinstance(left, Literal) and left.value is True:
            return right
        if expr.op == "or" and isinstance(left, Literal) and left.value is False:
            return right
        return None

    def fold_builtin(self, expr: Call):
        values = [arg.value for arg in expr.args]
        try:
            if expr.name == "len" and isinstance(values[0], str):
                return self.literal(len(values[0]), "int", expr)
            if expr.name == "str":
                return self.literal(self.to_text(values[0]), "string", expr)
            if expr.name == "int":
                return self.literal(int(values[0]), "int", expr)
            if expr.name == "float":
                return self.literal(float(values[0]), "float", expr)
            if expr.name == "abs":
                value = abs(values[0])
                return self.literal(value, "float" if isinstance(value, float) else "int", expr)
            if expr.name in {"min", "max"}:
                value = min(values) if expr.name == "min" else max(values)
                return self.literal(value, "float" if isinstance(value, float) else "int", expr)
        except Exception:
            return None
        return None

    def is_pure(self, expr) -> bool:
        if isinstance(expr, (Literal, Variable)):
            return True
        if isinstance(expr, Binary):
            return self.is_pure(expr.left) and self.is_pure(expr.right)
        if isinstance(expr, Unary):
            return self.is_pure(expr.operand)
        if isinstance(expr, ListLiteral):
            return all(self.is_pure(item) for item in expr.items)
        if isinstance(expr, Member):
            expr.target = self.optimize_expr(expr.target, env)
            return expr
        if isinstance(expr, Index):
            return self.is_pure(expr.target) and self.is_pure(expr.index)
        if isinstance(expr, Member):
            return self.is_pure(expr.target)
        if isinstance(expr, ToString):
            return self.is_pure(expr.operand)
        return False
