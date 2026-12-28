"""Bounded interpreter for conditional integer operations; no execution of user code."""

from __future__ import annotations

import ast
import operator
import re
from typing import Any, Optional

_ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_ALLOWED_CMPS = {
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}

_NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}


class CustomOperationEvaluator:
    def __init__(self, definitions: dict[str, tuple[str, str, str]], question: str) -> None:
        self.budget = 12000
        self.definitions = definitions
        self.question = question
        self.variables: dict[str, int] = {}

    @classmethod
    def from_question(cls, text: str) -> "CustomOperationEvaluator":
        definitions: dict[str, tuple[str, str, str]] = {}
        for line in text.splitlines():
            line = line.strip()
            m = re.match(
                r"\$a\s+(.+?)\s+b\$\s+equals\s+\$([^$\n]+?)\$\s+if\s+\$([^$\n]+?)\$[;,\s]+(?:and\s+)?(?:otherwise,\s+it\s+equals\s+|otherwise\s*)\$([^$\n]+?)\$",
                line,
            )
            if not m:
                m = re.match(
                    r"\$a\s+(.+?)\s+b\$\s+equals\s+\$([^$\n]+?)\$\s+if\s+\$([^$\n]+?)\$\s+and\s+\$([^$\n]+?)\$\s+otherwise",
                    line,
                )
            if not m:
                m = re.match(
                    r"\$a\s+(.+?)\s+b\$\s+equals\s+\$([^$\n]+?)\$\s+if\s+either\s+\$a\$\s+or\s+\$b\$\s+is\s+prime\s+and\s+\$([^$\n]+?)\$\s+otherwise",
                    line,
                )
                if m:
                    op, true_expr, false_expr = m.groups()
                    definitions[op.strip()] = (
                        true_expr.strip(),
                        "either a or b is prime",
                        false_expr.strip(),
                    )
                    continue
            if m:
                op, true_expr, cond_expr, false_expr = m.groups()
                definitions[op.strip()] = (true_expr.strip(), cond_expr.strip(), false_expr.strip())
        if len(definitions) != len(re.findall(r"(?m)^\s*\$a\s", text)):
            raise ValueError("ambiguous operation definitions")
        if not definitions:
            raise ValueError("no custom operation definitions found")
        return cls(definitions, text)

    def solve(self) -> int:
        for name, expr in re.findall(
            r"Let\s+([A-Z])\s*=\s*(.+?)(?=\nLet\s+[A-Z]\s*=|\nCompute|\Z)",
            self.question,
            flags=re.S,
        ):
            expr = expr.strip()
            if expr.endswith("."):
                expr = expr[:-1].strip()
            value = self.eval_expr(expr)
            self.variables[name] = value

        m = re.search(r"Compute\s+(.+?)\.\s*(?:Your final answer|$)", self.question, flags=re.S)
        if not m:
            raise ValueError("no Compute expression found")
        result = self.eval_expr(m.group(1).strip())

        return result

    def eval_expr(self, expr: str, local_vars: Optional[dict[str, int]] = None) -> int:
        self.budget -= 1
        if self.budget < 0:
            raise ValueError("operation budget exhausted")
        local_vars = local_vars or {}
        expr = self._normalize(expr)
        value, pos = self._parse_value(expr, 0, local_vars)
        while True:
            pos = self._skip_ws(expr, pos)
            if pos >= len(expr):
                return int(value)
            op_run, pos = self._parse_operator_run(expr, pos)
            right, pos = self._parse_value(expr, pos, local_vars)
            value = self._apply_operator_run(value, op_run, right)

    def _normalize(self, expr: str) -> str:
        expr = expr.strip().strip("$").strip()
        for word, value in _NUMBER_WORDS.items():
            expr = re.sub(rf"\b{word}\b", str(value), expr, flags=re.I)
        while self._has_wrapping_parens(expr):
            expr = expr[1:-1].strip()
        return expr

    def _has_wrapping_parens(self, expr: str) -> bool:
        if not (expr.startswith("(") and expr.endswith(")")):
            return False
        depth = 0
        for idx, ch in enumerate(expr):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and idx != len(expr) - 1:
                    return False
        return depth == 0

    def _skip_ws(self, expr: str, pos: int) -> int:
        while pos < len(expr) and expr[pos].isspace():
            pos += 1
        return pos

    def _parse_value(self, expr: str, pos: int, local_vars: dict[str, int]) -> tuple[int, int]:
        pos = self._skip_ws(expr, pos)
        if pos >= len(expr):
            raise ValueError("unexpected end of expression")
        if expr[pos] == "-" and not (pos + 1 < len(expr) and expr[pos + 1].isdigit()):
            value, new_pos = self._parse_value(expr, pos + 1, local_vars)
            return -value, new_pos
        if expr[pos] == "(":
            depth = 1
            end = pos + 1
            while end < len(expr) and depth:
                if expr[end] == "(":
                    depth += 1
                elif expr[end] == ")":
                    depth -= 1
                end += 1
            if depth:
                raise ValueError("unbalanced parentheses")
            return self.eval_expr(expr[pos + 1 : end - 1], local_vars), end
        m = re.match(r"-?\d+", expr[pos:])
        if m:
            return int(m.group(0)), pos + len(m.group(0))
        fm = re.match(r"(max|min|gcd)\s*\(", expr[pos:])
        if fm:
            name = fm.group(1)
            start = pos + len(fm.group(0)) - 1
            depth = 1
            end = start + 1
            while end < len(expr) and depth:
                if expr[end] == "(":
                    depth += 1
                elif expr[end] == ")":
                    depth -= 1
                end += 1
            if depth:
                raise ValueError(f"unbalanced {name} call")
            args = self._split_args(expr[start + 1 : end - 1])
            values = [self.eval_expr(arg, local_vars) for arg in args]
            if name == "max":
                return max(values), end
            if name == "min":
                return min(values), end
            if name == "gcd":
                import math

                if len(values) != 2:
                    raise ValueError("gcd requires two args")
                return math.gcd(values[0], values[1]), end
        m = re.match(r"[A-Za-z]", expr[pos:])
        if m:
            name = m.group(0)
            if name in local_vars:
                return int(local_vars[name]), pos + 1
            if name in self.variables:
                return int(self.variables[name]), pos + 1
            raise ValueError(f"unknown variable {name}")
        raise ValueError(f"expected value at {expr[pos : pos + 20]!r}")

    def _split_args(self, text: str) -> list[str]:
        args: list[str] = []
        depth = 0
        start = 0
        for idx, ch in enumerate(text):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 0:
                args.append(text[start:idx].strip())
                start = idx + 1
        tail = text[start:].strip()
        if tail:
            args.append(tail)
        return args

    def _parse_operator_run(self, expr: str, pos: int) -> tuple[list[str], int]:
        pos = self._skip_ws(expr, pos)
        operators = sorted(set(self.definitions) | {"+", "-", "*", "/", "%"}, key=len, reverse=True)
        run: list[str] = []
        while pos < len(expr):
            pos = self._skip_ws(expr, pos)
            matched = None
            for op in operators:
                if expr.startswith(op, pos):
                    matched = op
                    break
            if matched is None:
                break
            run.append(matched)
            pos += len(matched)
            lookahead = self._skip_ws(expr, pos)
            if lookahead < len(expr) and (
                expr[lookahead].isdigit()
                or expr[lookahead].isalpha()
                or expr[lookahead] == "("
                or (
                    expr[lookahead] == "-"
                    and lookahead + 1 < len(expr)
                    and (
                        expr[lookahead + 1].isdigit()
                        or expr[lookahead + 1].isalpha()
                        or expr[lookahead + 1] == "("
                    )
                )
            ):
                break
        if not run:
            raise ValueError(f"expected operator at {expr[pos : pos + 20]!r}")
        return run, pos

    def _apply_operator_run(self, left: int, op_run: list[str], right: int) -> int:
        value = left
        for op in op_run:
            if max(value.bit_length(), right.bit_length()) > 1024:
                raise ValueError("integer out of range")
            value = self._apply_operator(value, op, right)
        return int(value)

    def _apply_operator(self, a: int, op: str, b: int) -> int:
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            return int(a / b)
        if op == "%":
            return a % b
        if op not in self.definitions:
            raise ValueError(f"unknown operator {op}")
        true_expr, cond_expr, false_expr = self.definitions[op]
        branch = true_expr if self._eval_condition(cond_expr, a, b) else false_expr
        return self.eval_expr(branch, {"a": a, "b": b})

    def _eval_condition(self, expr: str, a: int, b: int) -> bool:
        text = self._normalize(expr)
        text = text.replace("|a-b|", f"abs({a}-{b})")
        text = re.sub(r"\ba\b", str(a), text)
        text = re.sub(r"\bb\b", str(b), text)
        text = re.sub(
            r"\beither\s+(-?\d+)\s+or\s+(-?\d+)\s+is\s+prime",
            lambda m: str(self._is_prime(int(m.group(1))) or self._is_prime(int(m.group(2)))),
            text,
        )
        text = text.replace("gcd", "math_gcd")
        try:
            return bool(self._safe_condition_eval(text))
        except Exception:
            return self._eval_custom_condition(text)

    def _eval_custom_condition(self, expr: str) -> bool:
        parts, comparators = self._split_comparison_chain(expr)
        if not comparators:
            return bool(self.eval_expr(expr))
        values = [self.eval_expr(part.strip()) for part in parts]
        for left, op, right in zip(values, comparators, values[1:]):
            if op == "==" and not (left == right):
                return False
            if op == "!=" and not (left != right):
                return False
            if op == ">=" and not (left >= right):
                return False
            if op == "<=" and not (left <= right):
                return False
            if op == ">" and not (left > right):
                return False
            if op == "<" and not (left < right):
                return False
        return True

    def _split_comparison_chain(self, expr: str) -> tuple[list[str], list[str]]:
        custom_ops = sorted(self.definitions, key=len, reverse=True)
        parts: list[str] = []
        comparators: list[str] = []
        start = 0
        pos = 0
        depth = 0
        while pos < len(expr):
            ch = expr[pos]
            if ch == "(":
                depth += 1
                pos += 1
                continue
            if ch == ")":
                depth -= 1
                pos += 1
                continue
            if depth == 0:
                matched_custom = next((op for op in custom_ops if expr.startswith(op, pos)), None)
                if matched_custom:
                    pos += len(matched_custom)
                    continue
                for op in ("==", "!=", ">=", "<=", ">", "<"):
                    if expr.startswith(op, pos):
                        parts.append(expr[start:pos].strip())
                        comparators.append(op)
                        pos += len(op)
                        start = pos
                        break
                else:
                    pos += 1
                continue
            pos += 1
        if comparators:
            parts.append(expr[start:].strip())
        return parts, comparators

    def _safe_condition_eval(self, expr: str) -> Any:
        import math

        tree = ast.parse(expr, mode="eval")

        def ev(node: ast.AST) -> Any:
            if isinstance(node, ast.Expression):
                return ev(node.body)
            if isinstance(node, ast.Constant):
                if isinstance(node.value, (bool, int, float)):
                    return node.value
                raise ValueError("bad condition constant")
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
                return -ev(node.operand)
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                return not bool(ev(node.operand))
            if isinstance(node, ast.BoolOp):
                vals = [bool(ev(v)) for v in node.values]
                return all(vals) if isinstance(node.op, ast.And) else any(vals)
            if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINOPS:
                return _ALLOWED_BINOPS[type(node.op)](ev(node.left), ev(node.right))
            if isinstance(node, ast.Compare):
                left = ev(node.left)
                for op, comp in zip(node.ops, node.comparators):
                    right = ev(comp)
                    fn = _ALLOWED_CMPS.get(type(op))
                    if fn is None or not fn(left, right):
                        return False
                    left = right
                return True
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                args = [ev(a) for a in node.args]
                if node.func.id == "abs":
                    return abs(args[0])
                if node.func.id == "math_gcd":
                    return math.gcd(args[0], args[1])
            raise ValueError(f"unsupported condition node {type(node).__name__}")

        return ev(tree)

    def _is_prime(self, n: int) -> bool:
        if n > 100_000_000:
            raise ValueError("primality bound")
        if n < 2:
            return False
        for i in range(2, int(n**0.5) + 1):
            if n % i == 0:
                return False
        return True
