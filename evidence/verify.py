"""Verify the offline ledgers, optionally replay the runtime against pinned upstream tasks.

No model, credential, download or write. See README.md for data locations.
"""

import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from os1_runtime import OS1, compare_pairs
from os1_runtime.runtime import PROMPT

HERE = Path(__file__).resolve().parent
SCORER = "4b4f06e5babb015de2ba639bae995a5526182ffb5b5890af54dfcf038580eb34"
ARCHIVE = "2bdf53ac359543dcdc38d55bc6513e78df120363f8f44870716e909f4606de15"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def load(path):
    return json.loads(path.read_bytes())


def integrity():
    for line in (HERE / "SHA256SUMS").read_text().splitlines():
        expected, name = line.split("  ", 1)
        path = (HERE / name).resolve()
        check(
            HERE in path.parents and digest(path.read_bytes()) == expected, "changed file: " + name
        )


def rows(name, n):
    folder = HERE / name
    cases = [json.loads(line) for line in (folder / "answers.jsonl").read_bytes().splitlines()]
    with (folder / "paired.csv").open(encoding="utf8", newline="") as f:
        labels = list(csv.DictReader(f))
    check(len(cases) == len(labels) == len({x["id"] for x in cases}) == n, "wrong cohort size")
    fields = ("control", "prompt", "runtime") if name == "bbeh50" else ("control", "runtime")
    for x, r in zip(cases, labels):
        check(x["id"] == r["id"] and all(r[f] in ("0", "1") for f in fields), "invalid grade")
        if name == "bbeh50":
            check(r["family"] == x["family"] and r["decision"] == x["decision"], "family mismatch")
    return cases, labels


def transition(labels, reference, variant):
    pairs = (
        {"id": r["id"], "before": r[reference] == "1", "after": r[variant] == "1"} for r in labels
    )
    result = compare_pairs(pairs, reference=reference, variant=variant)
    return {k: v for k, v in result.items() if not k.endswith("_ids")}


def bbeh_totals(cases, labels):
    check(len({x["family"] for x in cases}) == 23, "missing task families")
    totals = Counter()
    for i, x in enumerate(cases):
        check(x["id"] == f"bbeh50-{i:02d}", "row order changed")
        for arm in ("control", "prompt"):
            a = x[arm]
            check(a["n"] == 2 * i + 1 + int((i % 2 == 0) == (arm == "prompt")), "order mismatch")
            totals[arm + "_tokens"] += a["input_tokens"] + a["output_tokens"]
        check(x["decision"] in ("adopt", "fallback"), "invalid decision")
        if x["decision"] == "fallback":
            check(x["control"]["answer"] == x["runtime"], "changed fallback")
        totals[x["decision"]] += 1
    return dict(
        totals=totals,
        comparisons=[
            transition(labels, a, b)
            for a, b in [("control", "prompt"), ("control", "runtime"), ("prompt", "runtime")]
        ],
    )


def abcd_totals(cases, labels):
    last = {}
    locks = {}
    answers = {}
    totals = Counter()
    for x in cases:
        key = x["source_id"]
        depth = x["depth"]
        check(
            depth == 1 + last.get(key, 0) and x["id"] == f"{key:06d}_k{depth:02d}", "prefix order"
        )
        last[key] = depth
        u = x["input_tokens"] + x["output_tokens"]
        z = x["reasoning_tokens"]
        check(0 <= z <= x["output_tokens"] and x["input_tokens"] >= 0, "usage mismatch")
        totals["control_tokens"] += u
        totals["control_reasoning"] += z
        if x["policy"] == "EXACT_A_BYTE_FALLBACK":
            check(
                x["runtime"] == x["control"] and x["donor"] is None and key not in locks,
                "fallback mismatch",
            )
            totals["runtime_tokens"] += u
            totals["runtime_reasoning"] += z
            totals["fallback"] += 1
        else:
            check(x["policy"] == "CERTIFIED_DEPTH_STOP" and depth >= 5, "invalid stop")
            locks.setdefault(key, depth - 1)
            check(
                locks[key] == x["donor"]
                and x["runtime"]
                == answers[key, x["donor"]]
                == answers[key, depth - 1]
                == answers[key, depth - 2],
                "invalid donor",
            )
            totals["skipped"] += 1
        answers[key, depth] = x["runtime"]
    check(len(last) == 100, "missing conversations")
    return dict(totals=totals, comparisons=[transition(labels, "control", "runtime")])


def bbeh_replay(root, config, cases):
    """Recreate requests and local decisions without passing keys or grades to OS1."""
    control = (HERE / "bbeh50/control.txt").read_bytes().decode("utf8")
    check(digest(PROMPT.encode()) == config["prompt_sha256"], "prompt drift")
    sources = {}
    for path, expected in config["tasks"].items():
        data = (root / path).read_bytes()
        check(digest(data) == expected, "unexpected BBEH data: " + path)
        sources[path] = json.loads(data)["examples"]
    targets = []
    predictions = []
    for r in cases:
        source = "bbeh/benchmark_tasks/bbeh_" + r["family"].replace(" ", "_") + "/task.json"
        example = sources[source][r["source_index"]]
        question = example["input"]
        check(digest(question.encode()) == r["input_sha256"], "question mismatch")
        for arm in ("control", "prompt"):
            system = (PROMPT + "\n" if arm == "prompt" else "") + control
            messages = [dict(role="system", content=system), dict(role="user", content=question)]
            req = dict(config["request"], messages=messages)
            check(digest(encode(req)) == r[arm]["request_sha"], "prompt, settings or input changed")
        result = OS1().answer(question, baseline=r["control"]["answer"])
        check(
            result.answer == r["runtime"]
            and all(result.receipt[k] == r[k] for k in ("decision", "reason", "verifier")),
            "runtime mismatch " + r["id"],
        )
        predictions.append((r["control"]["answer"], r["prompt"]["answer"], result.answer))
        targets.append(example["target"])
    # Only run the pinned, hash-checked official evaluator, never arbitrary checkout code.
    code = (root / "bbeh/evaluate.py").read_bytes()
    check(digest(code) == config["evaluator_sha256"] == SCORER, "unrecognized BBEH scorer")
    namespace = {}
    exec(compile(code.split(b"# Examples")[0], "bbeh/evaluate.py", "exec"), namespace)
    score = namespace["evaluate_correctness"]
    return [tuple(int(score(v, gold)) for v in row) for row, gold in zip(predictions, targets)]


def abcd_replay(archive, config, cases):
    raw = archive.read_bytes()
    check(digest(raw) == config["archive_sha256"] == ARCHIVE, "wrong ABCD archive")
    dataset = json.loads(gzip.decompress(raw))
    customers = {(split, r["convo_id"]): r for split in ("dev", "test") for r in dataset[split]}
    sessions = {}
    results = []
    targets = []
    for r in cases:
        key = (r["split"], r["source_id"])
        convo = customers[key]
        turns = [text for role, text in convo["original"] if role == "customer"]
        if key not in sessions:
            sessions[key] = OS1().intent_session()
        session = sessions[key]
        check(r["control"] in session.labels and r["runtime"] in session.labels, "unknown label")
        from os1_runtime._labels import build_messages

        messages = build_messages(session.labels, turns[: r["depth"]])
        request = dict(
            config["request"], instructions=messages[0]["content"], input=messages[1]["content"]
        )
        check(digest(encode(request)) == r["request_sha"], "classifier request changed")
        out = session.step(turns[r["depth"] - 1], baseline=r["control"])
        check(
            out.answer == r["runtime"]
            and out.receipt["policy"] == r["policy"]
            and out.receipt["reason"] == r["reason"]
            and out.receipt["donor_depth"] == r["donor"],
            "ABCD runtime mismatch " + r["id"],
        )
        results.append((r["control"], out.answer))
        targets.append(convo["delexed"][0]["targets"][0])
    check(
        sum(sum(w == "customer" for w, _ in customers[k]["original"]) for k in sessions)
        == len(cases),
        "incomplete conversation",
    )
    return [tuple(int(value == gold) for value in row) for row, gold in zip(results, targets)]


def verify_grades(scores, labels, fields):
    expected = [tuple(int(r[f]) for f in fields) for r in labels]
    check(scores == expected, "grade discrepancy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bbeh", type=Path, help="pinned BBEH repository root")
    parser.add_argument("--abcd", type=Path, help="pinned abcd_v1.1.json.gz file")
    args = parser.parse_args()
    integrity()
    protocol = load(HERE / "protocol.json")
    b, bl = rows("bbeh50", 50)
    a, al = rows("abcd", 1028)
    result = {"bbeh50": bbeh_totals(b, bl), "abcd": abcd_totals(a, al)}
    check(result == load(HERE / "summary.json"), "recount mismatch")
    checked = []
    if args.bbeh:
        verify_grades(
            bbeh_replay(args.bbeh, protocol["bbeh"], b), bl, ("control", "prompt", "runtime")
        )
        checked.append("bbeh50")
    if args.abcd:
        verify_grades(abcd_replay(args.abcd, protocol["abcd"], a), al, ("control", "runtime"))
        checked.append("abcd")
    print(
        json.dumps(
            dict(mode=protocol["mode"], recounted=result, replayed_and_regraded=checked), indent=2
        )
    )


if __name__ == "__main__":
    main()
