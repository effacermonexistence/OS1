"""ABCD compact request and answer grammar; no transport."""

import re

SYSTEM_PROMPT = (
    "You are an intent classifier for retail customer-support transcripts. "
    "You are shown the first messages written by the customer, in order. "
    "Identify the single intent of the conversation. "
    "Reply with exactly one label from the inventory you are given, and nothing else: "
    "no explanation, no punctuation, no quotation marks."
)

_WORD = re.compile(r"[a-z0-9_]+")


def build_user_prompt(labels: list[str], customer_turns: list[str]) -> str:
    inventory = ", ".join(labels)
    lines = [f"{i + 1}. {text}" for i, text in enumerate(customer_turns)]
    return (
        "INTENT LABELS (choose exactly one):\n"
        f"{inventory}\n\n"
        f"CUSTOMER MESSAGES (first {len(customer_turns)} of the conversation):\n"
        + "\n".join(lines)
        + "\n\nReply with exactly one label from the inventory above."
    )


def build_messages(labels: list[str], customer_turns: list[str]) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(labels, customer_turns)},
    ]


def normalize_answer(text: str, labels: list[str]) -> str:
    """Map raw model text to a label in `labels`, or to 'INVALID'."""
    if not isinstance(text, str):
        return "INVALID"
    lowered = text.strip().lower()
    lowered = lowered.strip("`'\" \t\r\n.:;!?*")
    squashed = re.sub(r"[\s\-]+", "_", lowered)
    squashed = re.sub(r"_+", "_", squashed).strip("_")
    label_set = set(labels)
    if squashed in label_set:
        return squashed
    # Lenient pass: a unique inventory label occurring as a whole token run.
    tokens = _WORD.findall(squashed)
    joined = "_".join(tokens)
    hits = []
    for label in labels:
        if label == joined:
            hits = [label]
            break
        if f"_{label}_" in f"_{joined}_":
            hits.append(label)
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        # Longest-match wins only when it strictly contains every rival.
        longest = max(hits, key=len)
        if all(other == longest or other in longest for other in hits):
            return longest
    return "INVALID"
