"""Optional OS1 stdio endpoint. Host supplies prompts and prior answers, never credentials."""

from __future__ import annotations
from typing import Optional

from .comparison import compare_pairs
from .runtime import OS1, PROMPT, NeedsBaseline


def _result(result):
    return {
        "status": result.receipt["decision"],
        "answer": result.answer,
        "receipt": result.receipt,
    }


def os1_policy() -> str:
    """Return the public OS1 reasoning guide for the host to review. Reading it does not enable it."""
    return PROMPT


def os1_solve(question: str, baseline: Optional[str] = None) -> dict:
    """Try a local solver for arithmetic, brackets, Boolean choices, swaps, adjective order or tables. If needs_baseline, use the host's original model once. No model calls."""
    try:
        return _result(OS1().answer(question, baseline=baseline))
    except NeedsBaseline:
        return {"status": "needs_baseline", "answer": None, "adapter_calls": 0}


def os1_intent(turns: list[str], prior_answers: list[str], baseline: Optional[str] = None) -> dict:
    """Classify one single-intent retail case. Supply all customer turns and one actual answer per earlier turn. Start fresh on topic change. No state retained."""
    if not turns or len(turns) != len(prior_answers) + 1:
        raise ValueError("expected one prior answer per previous turn")
    session = OS1().intent_session()
    for turn, answer in zip(turns[:-1], prior_answers):
        result = session.step(turn, baseline=answer)
        if result.answer != answer:
            raise ValueError("inconsistent carry; check case boundaries and previous answers")
    try:
        return _result(session.step(turns[-1], baseline=baseline))
    except NeedsBaseline:
        return {
            "status": "needs_baseline",
            "answer": None,
            "adapter_calls": 0,
            "labels": list(session.labels),
            "depth": len(turns),
        }


def os1_compare(reference: str, variant: str, rows: list[dict]) -> dict:
    """Recount all already graded pairs: id (unique string), before and after (booleans). Reports fixes, broken correct cases and net, not independent grading."""
    return compare_pairs(rows, reference=reference, variant=variant)


def main():
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise SystemExit("Install the OS1 mcp extra with Python 3.12 to run os1-mcp.") from exc
    server = FastMCP("OS1", log_level="ERROR")
    for fn in (os1_solve, os1_intent, os1_compare, os1_policy):
        server.tool()(fn)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
