"""Restricted numerical / three-valued Boolean evaluator."""

from __future__ import annotations

import ast
import hashlib
import json
import operator
import re
from dataclasses import dataclass
from typing import Any

_CAPITAL_FACTS = {
    "nepal": "kathmandu",
    "jordan": "amman",
    "azerbaijan": "baku",
    "armenia": "yerevan",
    "france": "paris",
    "germany": "berlin",
    "italy": "rome",
    "spain": "madrid",
    "japan": "tokyo",
    "south korea": "seoul",
}


def capital_fact_table_count() -> int:
    return len(_CAPITAL_FACTS)


def capital_fact_table_hash() -> str:
    payload = json.dumps(_CAPITAL_FACTS, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CapitalFactTrace:
    used_capital_facts: bool
    capital_fact_keys_used: tuple[str, ...]
    factual_lookup_used: bool
    pure_symbolic_ast_only: bool
    fact_table_version_hash: str
    fact_table_count: int

    @classmethod
    def none(cls) -> "CapitalFactTrace":
        return cls(
            used_capital_facts=False,
            capital_fact_keys_used=(),
            factual_lookup_used=False,
            pure_symbolic_ast_only=True,
            fact_table_version_hash=capital_fact_table_hash(),
            fact_table_count=capital_fact_table_count(),
        )


class _UnknownTruthValue:
    def __repr__(self) -> str:
        return "UNKNOWN_TRUTH_VALUE"


UNKNOWN_TRUTH_VALUE = _UnknownTruthValue()


def _is_unknown_truth(value: Any) -> bool:
    return value is UNKNOWN_TRUTH_VALUE


def _truthy_or_unknown(value: Any) -> bool | _UnknownTruthValue:
    if _is_unknown_truth(value):
        return UNKNOWN_TRUTH_VALUE
    return bool(value)


def _replace_capital_fact(
    match: re.Match[str], *, fact_trace: dict[str, Any], allow_capital_facts: bool
) -> str:
    country = match.group(1).strip().lower()
    proposed = match.group(2).strip().rstrip(".").lower()
    fact_trace["factual_lookup_used"] = True
    fact_trace["pure_symbolic_ast_only"] = False
    if not allow_capital_facts:
        raise ValueError("capital facts disabled for pure symbolic policy")
    expected = _CAPITAL_FACTS.get(country)
    if expected is None:
        fact_trace.setdefault("unknown_capital_fact_keys", set()).add(country)
        return "__UNKNOWN_CAPITAL_FACT__"
    fact_trace["used_capital_facts"] = True
    fact_trace["capital_fact_keys_used"].add(country)
    return "True" if expected and proposed == expected else "False"


def _english_bool_to_python(
    expr: str, *, allow_capital_facts: bool = True
) -> tuple[str, CapitalFactTrace]:
    text = expr.strip()
    fact_trace: dict[str, Any] = {
        "used_capital_facts": False,
        "capital_fact_keys_used": set(),
        "unknown_capital_fact_keys": set(),
        "factual_lookup_used": False,
        "pure_symbolic_ast_only": True,
    }
    text = re.sub(
        r"\bThe capital of ([A-Za-z][A-Za-z ]*?) is ([A-Za-z][A-Za-z ]*?)(?=\.|\b(?:and|or)\b|\)|$)",
        lambda m: _replace_capital_fact(
            m, fact_trace=fact_trace, allow_capital_facts=allow_capital_facts
        ),
        text,
    )
    replacements = [
        (r"\bis greater than or equal to\b", ">="),
        (r"\bis less than or equal to\b", "<="),
        (r"\bis greater than\b", ">"),
        (r"\bis less than\b", "<"),
    ]
    for pattern, repl in replacements:
        text = re.sub(pattern, repl, text, flags=re.I)
    text = re.sub(r"\b(True|False)\.", r"\1", text)
    text = re.sub(r"\b(__UNKNOWN_CAPITAL_FACT__)\.", r"\1", text)
    return text, CapitalFactTrace(
        used_capital_facts=bool(fact_trace["used_capital_facts"]),
        capital_fact_keys_used=tuple(sorted(fact_trace["capital_fact_keys_used"])),
        factual_lookup_used=bool(fact_trace["factual_lookup_used"]),
        pure_symbolic_ast_only=bool(fact_trace["pure_symbolic_ast_only"]),
        fact_table_version_hash=capital_fact_table_hash(),
        fact_table_count=capital_fact_table_count(),
    )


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


def safe_eval_expr(expr: str) -> Any:
    tree = ast.parse(expr, mode="eval")
    nodes = list(ast.walk(tree))
    if len(nodes) > 2048 or any(isinstance(n, (ast.keyword, ast.Starred)) for n in nodes):
        raise ValueError("unsupported expression")

    def ev(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Name) and node.id == "__UNKNOWN_CAPITAL_FACT__":
            return UNKNOWN_TRUTH_VALUE
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (bool, int, float)):
                return node.value
            raise ValueError("unsupported constant")
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            operand = _truthy_or_unknown(ev(node.operand))
            if _is_unknown_truth(operand):
                return UNKNOWN_TRUTH_VALUE
            return not bool(operand)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                saw_unknown = False
                for child in node.values:
                    value = _truthy_or_unknown(ev(child))
                    if _is_unknown_truth(value):
                        saw_unknown = True
                        continue
                    if value is False:
                        return False
                return UNKNOWN_TRUTH_VALUE if saw_unknown else True
            if isinstance(node.op, ast.Or):
                saw_unknown = False
                for child in node.values:
                    value = _truthy_or_unknown(ev(child))
                    if _is_unknown_truth(value):
                        saw_unknown = True
                        continue
                    if value is True:
                        return True
                return UNKNOWN_TRUTH_VALUE if saw_unknown else False
        if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINOPS:
            left = ev(node.left)
            right = ev(node.right)
            if _is_unknown_truth(left) or _is_unknown_truth(right):
                return UNKNOWN_TRUTH_VALUE
            return _ALLOWED_BINOPS[type(node.op)](left, right)
        if isinstance(node, ast.Compare):
            left = ev(node.left)
            for op, comp in zip(node.ops, node.comparators):
                right = ev(comp)
                if _is_unknown_truth(left) or _is_unknown_truth(right):
                    return UNKNOWN_TRUTH_VALUE
                fn = _ALLOWED_CMPS.get(type(op))
                if fn is None:
                    raise ValueError("unsupported comparison")
                if not fn(left, right):
                    return False
                left = right
            return True
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"max", "min"}
        ):
            values = [ev(a) for a in node.args]
            if any(_is_unknown_truth(value) for value in values):
                return UNKNOWN_TRUTH_VALUE
            return max(values) if node.func.id == "max" else min(values)
        raise ValueError(f"unsupported expression node {type(node).__name__}")

    return ev(tree)
