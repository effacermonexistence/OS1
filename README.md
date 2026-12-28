# OS1

**A local reasoning runtime for agents.** Route a request, run a solver when the problem fits, check its answer, and call a model only if needed.

Created by **Ben** · [contact@omaragi.com](mailto:contact@omaragi.com) · Conversational identity: **Lua**

**[Connect your agent](docs/agents.md) · [Read the skill](skills/os1/SKILL.md) · [Inspect every fix and regression](evidence/README.md)**

## Try it on your agent

Give this instruction to an agent with tool access:

> Read https://github.com/effacermonexistence/OS1/blob/v0.3.1/docs/agents.md. Choose a supported integration for this host and ask before installing or changing settings. Use the local tools, not just the text. Show me an actual tool receipt for `7 * 8` and the fallback status for `Was it delivered?` without a baseline. If you cannot run tools, say so.

With Git and [uv](https://docs.astral.sh/uv/), try the pinned CLI without registering a service:

```sh
uvx --python 3.12 --from 'git+https://github.com/effacermonexistence/OS1.git@v0.3.1' os1-runtime ask '7 * 8' --json
```

Expect **56**, `adopt`, `rational_identity` and zero model calls. For repeated use, connect [the local MCP tools](docs/agents.md) or use the Python API. The MCP adapter only solves, checks, counts and returns instructions. It does not call a provider or change host settings.

## Check for regressions

Ask which answer sheet is the reference before reading a net score. In our **50-case BBEH development replay**, the runtime fixed 10 control errors and broke 0 control wins. Compared with the prompt-only sheet it fixed 13 and broke 3. The prompt by itself fixed 3 and broke 3, with higher token use. These are cached comparisons, not an independent evaluation.

[Review the 50 pairs, the separate 1,028-turn ABCD ledger and the upstream regrade commands](evidence/README.md). From a checkout, run `python3 -m evidence.verify` for an offline recount. For new tasks use [your own paired outcomes](docs/agents.md#c-test-your-own-work).

## Install from GitHub

Python 3.9+ and Git. The core has no runtime dependencies. The optional MCP adapter uses the official Python SDK. No API key is required for the local tools.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install 'git+https://github.com/effacermonexistence/OS1.git@v0.3.1'
os1-runtime ask 'What is 6 * (8 - 1)?' --json
```

The arithmetic example returns **42**. Check `receipt.route`, `verifier`, `decision` and `adapter_calls`: this answer uses a local arithmetic solver, a rational identity check and **zero** adapter calls. Without `--json`, stdout is just the answer. For agent input, use `os1-runtime ask - --json` with the question on stdin.

**Connect a model for open-ended work.** If you use [Ollama](https://docs.ollama.com/api/chat), choose an installed local tag that supports `think: false`:

```sh
os1-runtime --ollama qwen3.5:4b ask 'What does a queued receipt prove?' --json
```

The adapter calls the local Ollama service once on fallback. It does not pull models. Verify your server and model settings before using sensitive input. For a different provider, pass a callable that accepts a list of role/content messages and returns text or `Reply`:

```python
from os1_runtime import OS1, ollama

engine = OS1(provider=ollama("qwen3.5:4b"))
result = engine.answer("Balanced: ([{}])")
print(result.answer, result.receipt)
```

Already have the host's answer? Pass `engine.answer(question, baseline=original_text)` to keep the exact original text on fallback without another call. If no baseline or adapter exists, unmatched inputs raise `NeedsBaseline` (CLI exit 3). Errors are not successful answers (CLI exit 2). No retries or implicit paid fallback.

## What runs

| Stage | Behavior |
| --- | --- |
| [RCC router](os1_runtime/solvers.py) | Detect a supported question shape. A family hint can narrow eligibility, never force acceptance. Use a dedicated session for ABCD. |
| Executor | Evaluate constrained arithmetic and custom operations, bracket sequences, Boolean choices, object swaps, adjective order or table queries. |
| [Semantic verifier](os1_runtime/runtime.py) | Check the candidate against the task, e.g. exact arithmetic, inverse permutations or graph reachability. Some checks reuse the parser or replay a computation, so parser errors can survive. |
| REVAS | Adopt a checked result, otherwise preserve the supplied baseline or invoke the chosen adapter once. A fallback is not labeled as verified. |
| Output | Return the answer and a route receipt. Adapter token counts are unknown unless supplied; reasoning is a component of output, not an additional total. No per-request data is saved by OS1. |

Since v0.3.1, ordinary fallback calls the host once with the original user text and **adds no OS1 prompt**. Keep your normal system instructions and model settings in the host adapter. For the previous prompt-injected behavior, explicitly set `OS1(provider=host_generate, include_os1_prompt=True)` or use `--os1-prompt` before the CLI subcommand. This opt-in can increase input tokens. It does not affect ABCD or an existing baseline. Solvers cover specific English grammars, not arbitrary prose.

## ABCD: stop paying for repeated intent classifications

For a **single retail-support intent**, send one new customer message per turn. The built-in [prefix estimator](os1_runtime/prefix.py) and [depth controller](os1_runtime/_depth.py) run **before** the adapter. Use a new session for each case. Reset on intent, customer, model or policy change. This is not a cache for open-ended chat.

```python
from os1_runtime import OS1, ollama

engine = OS1(intent_provider=ollama("qwen3.5:4b"))
case = engine.intent_session()
for turn in ["I forgot my password.", "How do I reset it?"]:
    result = case.step(turn)
    print(result.answer, result.receipt["policy"], result.receipt["adapter_calls"])
case.reset()
```

**Try the skip path without a model.** These are synthetic host responses, not a performance measurement. The first four turns supply existing answers. The fifth has no baseline: the installed estimator must actually certify the carry.

```sh
os1-runtime stream <<'JSONL'
{"task":"abcd","session":"one","turn":"My password isn't working. I cannot remember my password.","baseline":"recover_password"}
{"task":"abcd","session":"one","turn":"I forgot my password and I can't log in.","baseline":"recover_password"}
{"task":"abcd","session":"one","turn":"How do I reset my password?","baseline":"recover_password"}
{"task":"abcd","session":"one","turn":"I lost my password. I need a reset link.","baseline":"recover_password"}
{"task":"abcd","session":"one","turn":"I don't remember my password. Can you help me reset my password?"}
{"task":"reset","session":"one"}
JSONL
```

- In a single `stream` process, each session is isolated in memory. Use `{"question":"7*8"}` for independent solver requests. `--ollama MODEL` selects the general provider and `--intent-model MODEL` can select a separate classifier. Put model options before `stream`.
- Before certification, send the compact classifier request only, or preserve the supplied text. From depth 5, two consecutive exact inventory labels must match each other and the prefix prediction with confidence at least 0.975. The first admitted answer is carried byte-for-byte; later turns in that case stay locked even if the signal drifts. A wrong lock can propagate. Reset rather than mixing topics.
- The 47-label estimator ships with the package. It is a **public refit**, not the historical estimator. It uses hashed unigram/bigram counts from 5,522 train conversations in [ABCD v1.1](https://github.com/asappresearch/abcd/tree/6b8700ce67c6b37b062dd7a60abc76d7ef832a97), not raw training transcripts. [Build recipe](build_retail.py) · [Upstream notice](ABCD-LICENSE.txt). Thresholds are inherited, not recalibrated for every workload.
- For your own inventory use `PrefixNB.fit([(label, customer_turns), ...])` and pass it as `estimator=` to `intent_session`. A trusted external estimator can instead take a tuple of customer messages and return `(label, confidence_float)` with an explicit `labels=` inventory. Validate on your own distribution before relying on reuse.

## Agent and prompt entry points

- [Agent Skill](skills/os1/SKILL.md): install the `skills/os1` folder in your host’s skill directory. Enable the skill and make the MCP tools or installed `os1-runtime` command available to that host. Tool execution depends on host permissions.
- [Prompt only](OS1.txt): read as text, ask “Apply OS1 to this chat?” and apply only if accepted. Pasting text cannot install the executable.
- [Logic reference](reference/README.md): optional reading, not injected on each request.

## Check a checkout

```sh
python3 -m unittest discover -s tests -v
```

To test an installed MCP adapter with a real stdio client, run `python tests/check_mcp.py` in the activated MCP environment. [Agent setup and removal instructions](docs/agents.md).

For comparisons, freeze the model, inputs and scorer. Lock all routed answers before scoring. Report gains, regressions, fallbacks and actual usage separately. Replaying saved outputs is a diagnostic, not a new live run. The package does not modify host prompts, permissions or other applications automatically.

[MIT License](LICENSE)
