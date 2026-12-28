"""Use plain answers for ask; use JSONL as a pipe between an agent and OS1."""

import argparse
import http.client
import json
import sys

from . import OS1, NeedsBaseline, ollama
from .comparison import compare_pairs


def emit(result):
    print(
        json.dumps({"answer": result.answer, "receipt": result.receipt}, ensure_ascii=False),
        flush=True,
    )


def stream(engine):
    sessions = {}
    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        if not isinstance(request, dict):
            raise ValueError("expected JSON object")
        kind = request.get("task", "ask")
        if kind == "ask":
            if request.keys() - {"task", "question", "baseline", "family"}:
                raise ValueError("unexpected ask field")
            emit(
                engine.answer(
                    request["question"],
                    family=request.get("family"),
                    baseline=request.get("baseline"),
                )
            )
            continue
        sid = request.get("session")
        if not isinstance(sid, str) or not sid.strip():
            raise ValueError("session is required")
        if kind == "reset" and set(request) == {"task", "session"}:
            sessions.pop(sid, None)
            print('{"reset":true}', flush=True)
        elif kind == "abcd" and not request.keys() - {"task", "session", "turn", "baseline"}:
            if sid not in sessions:
                sessions[sid] = engine.intent_session()
            emit(sessions[sid].step(request["turn"], baseline=request.get("baseline")))
        else:
            raise ValueError("unknown task or field")


def main():
    parser = argparse.ArgumentParser(prog="os1-runtime")
    parser.add_argument("--ollama", metavar="LOCAL_MODEL", help="opt in to a local model fallback")
    parser.add_argument("--intent-model", help="optional separate local model for retail intents")
    parser.add_argument(
        "--os1-prompt",
        action="store_true",
        help="opt in to the full OS1 prompt on ordinary model fallback (adds input tokens)",
    )
    sub = parser.add_subparsers(dest="mode", required=True)
    ask = sub.add_parser("ask", help="one question; use - to read stdin")
    ask.add_argument("question")
    ask.add_argument("--family")
    ask.add_argument("--baseline", help="existing baseline text, instead of a new model call")
    ask.add_argument("--json", action="store_true", help="include route and token receipt")
    sub.add_parser("stream", help="JSONL ask / abcd / reset protocol")
    compare = sub.add_parser("compare", help="recount graded pairs from JSONL stdin")
    compare.add_argument("--reference", required=True)
    compare.add_argument("--variant", required=True)
    args = parser.parse_args()
    try:
        if args.mode == "compare":
            rows = (json.loads(line) for line in sys.stdin if line.strip())
            print(json.dumps(compare_pairs(rows, reference=args.reference, variant=args.variant)))
            return
        engine = OS1(
            ollama(args.ollama) if args.ollama else None,
            intent_provider=ollama(args.intent_model) if args.intent_model else None,
            include_os1_prompt=args.os1_prompt,
        )
        if args.mode == "stream":
            stream(engine)
        else:
            q = sys.stdin.read() if args.question == "-" else args.question
            result = engine.answer(q, baseline=args.baseline, family=args.family)
            if args.json:
                emit(result)
            else:
                sys.stdout.write(result.answer)
    except NeedsBaseline as exc:
        parser.exit(3, str(exc) + "\n")
    except (KeyError, TypeError, ValueError, OSError, http.client.HTTPException) as exc:
        parser.exit(
            2,
            f"Invalid request or model failure ({type(exc).__name__}); no answer committed for this row.\n",
        )


if __name__ == "__main__":
    main()
