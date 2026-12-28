"""Recount already graded pairs. No grader, answer selection or I/O."""

from __future__ import annotations


def compare_pairs(rows, *, reference: str, variant: str):
    """Use exactly one row per matched task. Never coerce a string to a verdict."""
    if (
        not all(isinstance(label, str) and label.strip() for label in (reference, variant))
        or reference.strip() == variant.strip()
    ):
        raise ValueError("give distinct reference and variant names")
    seen = set()
    fixed = []
    broken = []
    both_right = both_wrong = 0
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "before", "after"}:
            raise ValueError("expected id, before and after")
        key = row["id"]
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError("case IDs must be nonempty, unique strings")
        seen.add(key)
        pre, post = row["before"], row["after"]
        if type(pre) is not bool or type(post) is not bool:
            raise ValueError("before and after must be JSON booleans")
        if pre and post:
            both_right += 1
        elif pre:
            broken.append(key)
        elif post:
            fixed.append(key)
        else:
            both_wrong += 1
    if not seen:
        raise ValueError("no cases")
    return dict(
        compared_to=reference,
        variant=variant,
        cases=len(seen),
        fixed_count=len(fixed),
        broke_correct_count=len(broken),
        net=len(fixed) - len(broken),
        correct_before=both_right + len(broken),
        correct_after=both_right + len(fixed),
        both_correct=both_right,
        both_wrong=both_wrong,
        fixed_ids=fixed,
        broken_ids=broken,
    )
