"""RCC: recognize complete tasks. Unknown or ambiguous input is not executable."""

from __future__ import annotations

import ast
import csv
from dataclasses import dataclass
from fractions import Fraction
import io
import math
import operator
import re
from typing import Callable

from ._expressions import _english_bool_to_python, _is_unknown_truth, safe_eval_expr
from ._grammar import Adjectives, Table, parse_choices
from ._operators import CustomOperationEvaluator


@dataclass(frozen=True)
class Candidate:
    answer: str
    check: Callable[[str], bool]
    method: str


def require(ok):
    if not ok:
        raise ValueError("unresolved task constraints")


_NUMBER = re.compile(
    r"(?:(?:calculate|compute|evaluate)(?: the arithmetic expression)?\s*:\s*|what is\s+)?([0-9()+*/%.\t -]+)\??",
    re.I,
)
_PAIRS = {"(": ")", "[": "]", "{": "}", "<": ">"}
_BRACKETS = re.compile(r"(?:balanced:\s*|is this balanced\?\s*)([()\[\]{}<>]+)", re.I)
_PERSON = r"[A-Z][a-zA-Z]+"
FAMILIES = (
    "multistep arithmetic",
    "dyck languages",
    "boolean expressions",
    "shuffled objects",
    "hyperbaton",
    "buggy tables",
)


def route(text: str, hint: str | None = None) -> str:
    """A family tag constrains routing; it cannot force a mismatched solver."""
    if len(text) > 32768 or re.search(r"\d{65}", text):
        return "general"
    q = text.strip()
    if re.fullmatch(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", q):
        return "general"
    if (
        len(q) <= 512
        and _NUMBER.fullmatch(q)
        and re.search(r"[0-9]", q)
        and re.search(r"[+*/%-]", q)
    ) or (q.startswith("Consider the following new operations:") and len(q) < 8192):
        family = FAMILIES[0]
    elif _BRACKETS.fullmatch(q) or (
        q.lower().startswith("you are an expert in a language called dyck")
        and "mistake" in q
        and "\nThought " in q
    ):
        family = FAMILIES[1]
    elif re.match(
        r"From the following \w+ expressions, only one evaluates to true\. Which one is it\?\s*\(A\)",
        q,
    ):
        family = FAMILIES[2]
    elif (
        " is dancing with " in q and "Throughout the song" in q and "At the end of the dance" in q
    ) or re.match(_PERSON + r" has .+?\. ", q):
        family = FAMILIES[3]
    elif q.startswith(
        "In a variant of English, we are given that the following sentences have correct adjective order:"
    ):
        family = FAMILIES[4]
    elif (
        q.startswith("Table:\n")
        and "\nQuery:" in q
        or q.startswith("I have a table with ")
        and "the absolute difference between" in q
    ):
        family = FAMILIES[5]
    else:
        return "general"
    return family if hint in (None, "auto", family) else "general"


def exact(expr, variables=None):
    """A second arithmetic path: rational arithmetic instead of machine floats."""
    ops = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
    }

    def visit(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return Fraction(ast.get_source_segment(expr, n))
        if isinstance(n, ast.Name) and variables and n.id in variables:
            return Fraction(variables[n.id])
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -visit(n.operand)
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            return ops[type(n.op)](visit(n.left), visit(n.right))
        raise ValueError("unsupported arithmetic")

    return visit(ast.parse(expr, mode="eval").body)


def arithmetic(q):
    plain = _NUMBER.fullmatch(q)
    if plain:
        expr = plain[1].strip()
        require("**" not in expr and ".." not in expr and not re.search(r"\.\d*\.", expr))
        value = safe_eval_expr(expr)
        require(type(value) in (int, float) and math.isfinite(value))
        answer = str(int(value) if int(value) == value else value)
        return Candidate(answer, lambda s: Fraction(s) == exact(expr), "rational_identity")
    require(q.endswith("Your final answer must be in number form.") or q.endswith("."))
    calc = CustomOperationEvaluator.from_question(q)
    answer = str(calc.solve())
    target = re.findall(r"(?m)^Compute ([A-Z +\-*]+)\.", q)
    require(len(target) == 1 and len(calc.variables) == len(re.findall(r"(?m)^Let ", q)) > 0)

    def check(s):
        replay = CustomOperationEvaluator.from_question(q)
        return (
            str(replay.solve()) == s
            and replay.variables == calc.variables
            and exact(target[0], replay.variables) == int(s)
        )

    return Candidate(answer, check, "operator_replay_and_final_identity")


def dyck(q):
    plain = _BRACKETS.fullmatch(q)

    def push(stack, ch):
        if ch in _PAIRS:
            stack.append(ch)
        elif not stack or _PAIRS[stack.pop()] != ch:
            return False
        return True

    stack = []
    if plain:
        seq = plain[1]
        require(len(seq) <= 2048)
        answer = str(all(push(stack, c) for c in seq) and not stack).lower()

        def check(s):
            reduced = seq
            while True:
                before = reduced
                for left, right in _PAIRS.items():
                    reduced = reduced.replace(left + right, "")
                if before == reduced:
                    return str(not reduced).lower() == s

        return Candidate(answer, check, "pair_cancellation")
    seq = re.search(r"Input:\s*([()\[\]{}<>\s]+)\s*Thought 1:", q)
    require(seq)
    chars = "".join(seq[1].split())
    steps = re.findall(
        r"(?m)^Thought (\d+):\s*([()\[\]{}<>])\s*;\s*stack:\s*(empty|[()\[\]{}<> \t]+)$", q
    )
    for i, (number, seen, reported) in enumerate(steps):
        require(int(number) == i + 3 and i < len(chars))
        state = "" if reported.strip() == "empty" else "".join(reported.split())
        if seen != chars[i] or not push(stack, chars[i]) or "".join(stack) != state:

            def check(s):
                prior = ""
                for j, (n, c, record) in enumerate(steps[: i + 1]):
                    nxt = (
                        prior + c
                        if c in _PAIRS
                        else prior[:-1]
                        if prior and _PAIRS[prior[-1]] == c
                        else None
                    )
                    if chars[j] != c or nxt != ("".join(record.split()).replace("empty", "")):
                        return s == n
                    prior = nxt
                return False

            return Candidate(number, check, "first_inconsistent_transition")
    raise ValueError("incomplete trace")


def boolean(q):
    choices = parse_choices(q)
    require(list(choices) == list("ABCDE") and "five expressions" in q)
    require(len(q.splitlines()) - sum(not line.strip() for line in q.splitlines()) == 6)

    def value(expr):
        normalized, _ = _english_bool_to_python(expr)
        require("#" not in normalized and "__" not in expr)
        result = safe_eval_expr(normalized)
        require(not _is_unknown_truth(result) and type(result) is bool)
        return result

    matches = [k for k, expr in choices.items() if value(expr)]
    require(len(matches) == 1)

    def check(s):
        return all(value(expr) == (s == f"({k})") for k, expr in reversed(list(choices.items())))

    return Candidate("(" + matches[0] + ")", check, "unique_true_replay")


def shuffled(q):
    story, _, _ = q.partition("\nOptions:")
    # Line wrapping between the setup and operations does not change the ledger.
    story = " ".join(story.split())
    if "Throughout the song" in story:
        require(
            re.fullmatch(
                r"[A-Za-z, ]+ are dancers at a square dance\. At the start of a song, they each have a partner: .*",
                story,
            )
        )
        head, tail = story.split("Throughout the song, the dancers often trade partners. ")
        head = head.split("each have a partner: ")[1]
        moves, who = tail.split(" At the end of the dance, ")
        who = who.removesuffix(" is dancing with")
        verb = " is dancing with "
    else:
        head, tail = story.split(". ", 1)
        moves, who = tail.split(" What does ")
        who = who.removesuffix(" have?")
        require(story.endswith(" have?"))
        verb = " has "
    require(len(head) < 4096)
    items = [s.removeprefix("and ").split(verb) for s in head.rstrip(". ").split(", ")]
    require(all(len(it) == 2 and re.fullmatch(_PERSON, it[0]) and it[1] for it in items))
    owners = dict(items)
    require(len(items) == len(owners) and who in owners)
    actions = []
    labeled = {}
    for sentence in moves.rstrip(".").split(". "):
        sentence = re.sub(r"^(First|Then|Finally), ", "", sentence)
        m = re.fullmatch(r"(.+?)(?: \(let's call it Action (\d+)\))?", sentence)
        body, index = m.groups()
        again = re.fullmatch(r"Action (\d+) repeats", body)
        swap = re.fullmatch(
            rf"({_PERSON}) and ({_PERSON}) (?:swap|trade|switch)(?: partners| gifts| books)?", body
        )
        if again:
            action = labeled[again[1]]
        elif swap:
            action = swap.groups()
        else:
            require(
                body == "nothing happens for a while"
                or re.fullmatch(rf"{_PERSON} and {_PERSON} discuss something", body)
            )
            action = None
        if index:
            require(index not in labeled)
            labeled[index] = action
        if action:
            actions.append(action)
    require(actions)
    current = owners.copy()
    for a, b in actions:
        current[a], current[b] = current[b], current[a]
    choices = parse_choices(q) if "\nOptions:" in q else {}
    if choices:
        require(len(q.split("\nOptions:")[1].strip().splitlines()) == len(choices))

    def encode(obj):
        if not choices:
            return obj
        hits = [k for k, v in choices.items() if v == obj]
        require(len(hits) == 1)
        return f"({hits[0]})"

    def check(s):
        pos = who
        for a, b in reversed(actions):
            pos = b if pos == a else a if pos == b else pos
        return s == encode(owners[pos])

    return Candidate(encode(current[who]), check, "inverse_permutation")


def order(q):
    grammar = Adjectives()
    examples, choices = grammar._split_examples_and_options(q)
    phrases = grammar._parse_example_phrases(examples)
    require(len(phrases) >= 2 and choices.get("K", "").lower() == "none of the above")
    graph, _ = grammar._learn_order_graph(phrases)
    closure = grammar._transitive_closure(graph)
    require(closure and not any(k in v for k, v in closure.items()))
    units = {k: grammar._order_units_before_object(v) for k, v in choices.items() if k != "K"}
    require(units and all(1 <= len(u) <= 64 for u in units.values()))
    verdicts = {k: grammar._option_verdict(u, closure) for k, u in units.items()}
    require("unknown" not in verdicts.values())

    def encode(keys):
        return "".join(sorted(keys)) or "K"

    def check(s):
        def reachable(a, b):
            todo = [a]
            seen = set()
            while todo:
                x = todo.pop()
                if x == b:
                    return True
                if x not in seen:
                    seen.add(x)
                    todo.extend(graph.get(x, ()))
            return False

        return s == encode(
            k for k, u in units.items() if all(reachable(a, b) for a, b in zip(u, u[1:]))
        )

    return Candidate(
        encode(k for k, v in verdicts.items() if v == "valid"), check, "order_reachability"
    )


def table(q):
    if q.startswith("Table:\n"):
        data, query = q[7:].split("\nQuery:")
        grid = list(csv.reader(io.StringIO(data), strict=True))
        col, key = query.strip().split(" for ")
        header = grid[0]
        require(len(set(header)) == len(header) and all(len(r) == len(header) for r in grid))
        selected = [r for r in grid[1:] if r[0] == key]
        require(len(selected) == 1)
        return Candidate(
            selected[0][header.index(col)],
            lambda s: dict(zip(header, selected[0]))[col] == s,
            "unique_csv_lookup",
        )
    t = Table()
    headers, rows, _ = t._reconstruct_bbeh_table(q)
    size = re.search(r"table with (\d+) rows \(including the header\) and (\d+) columns", q)
    require(len(rows) + 1 == int(size[1]) and len(set(headers)) == len(headers) == int(size[2]))
    require(all(set(r) == set(headers) and "ERROR" not in r.values() for r in rows))
    answer, _ = t._answer_aggregate_query(q, headers, rows)

    def check(s):
        return (
            math.isfinite(float(s))
            and Table()._answer_aggregate_query(q, headers, rows[::-1])[0] == s
        )

    return Candidate(answer, check, "row_permutation_replay")


EXECUTORS = dict(zip(FAMILIES, (arithmetic, dyck, boolean, shuffled, order, table)))
