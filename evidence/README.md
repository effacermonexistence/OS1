# What did OS1 fix, and what did it break?

**Developer-run diagnostic replay.** These are previously examined cases, not a blind independent test or a leaderboard submission. All cases are included. Try the [agent integration](../docs/agents.md) on your tasks, or check the saved outputs below. No API key or model inference is needed for these checks.

## BBEH · 50 questions, 23 families

| Compared to → variant | Fixed | Broke correct | Net | Correct |
| --- | ---: | ---: | ---: | ---: |
| Control → prompt only | 3 | 3 | 0 | 6 → 6 |
| Control → runtime on cached control | 10 | 0 | +10 | 6 → 16 |
| Prompt only → same runtime sheet | 13 | 3 | +10 | 6 → 16 |

**Why the reference changes the answer.** On case `bbeh50-21` the prompt alone got a previously missed question right. The runtime had no accepted solver for it and kept the original wrong control answer. Against the control that is unchanged. Against the prompt it is a break. Cases `24` and `45` follow the same pattern. The runtime preserved the six control wins; 34 cases remained wrong. Eleven solver results were adopted and 39 answers fell back. The third row is a descriptive contrast, not evidence that adding the runtime on top of the prompt caused that change.

[All verdicts](bbeh50/paired.csv) · [Exact visible answers, request hashes and decisions](bbeh50/answers.jsonl) · [Control instructions](bbeh50/control.txt) · [OS1 instructions](../OS1.txt)

- **Model comparison:** local Qwen3.5 9B, separate requests, alternating order. Control = task instructions; prompt = OS1.txt, one newline, then the same instructions. Both used the same questions and settings, including a newline stop. This matters: some replies stopped after an introductory sentence. Full visible output strings are preserved, including mistakes. Reported input + generation: **60,310 → 123,501** tokens. The prompt increased usage in this sample.
- **Runtime comparison:** apply the public solver, verifier and fallback to each saved control. No fresh model call; no access to the prompt arm as a second candidate. This is not an end-to-end token measurement or a measurement of the default model callback. The sample was used during development, including a multiline parsing correction. No selection between answers by score.
- **Scoring:** the upstream BBEH evaluator on the raw visible answers. The original model prompts and the current agent skill are different artifacts; use the linked OS1.txt, not SKILL.md, to reconstruct these requests.

## ABCD · 100 conversations, 1,028 prefix decisions

| Compared to → variant | Fixed | Broke correct | Net | Correct |
| --- | ---: | ---: | ---: | ---: |
| Every prefix → bundled estimator and depth stop | 10 | 0 | +10 | 478 → 488 |

[All verdicts](abcd/paired.csv) · [Labels, donor depths and reported control usage](abcd/answers.jsonl) · [Estimator build](../build_retail.py)

The saved control model was GPT-5 nano at low reasoning effort. The shipped estimator skipped 155 of 1,028 classification calls. On the delivered route, counting the original usage on fallback and zero on carry gives **485,523 → 411,678 tokens** (−15.21%). Reasoning within output: **75,008 → 66,048** (−11.95%). Do not add that component a second time. These are reconstructed route totals, not new billing data. They exclude host overhead. A customer prefix is one decision, not an independent conversation.

Only the single-intent classifier uses this rule. No customer text, account details or model credentials are in these ledgers. The source ID and split identify a public dataset entry. Targets come from the upstream file, not the runtime. The controller locks on certification and can propagate mistakes. This comparison uses the **bundled refit**, not historical precomputed signals.

## Reproduce without a model

From the root of the OS1 checkout with Python 3.9+:

```sh
python3 -m evidence.verify
```

This checks the file digests, matched case counts, request order, fallback identity, carry donors, usage arithmetic and every transition count against [summary.json](summary.json). It **recounts** the supplied correctness flags. An empty `replayed_and_regraded` list means no upstream regrade was attempted.

For **replay and regrading**, supply the pinned public inputs. This example uses a new temporary directory. It downloads benchmark data, not models. The verifier itself does not make network requests.

```sh
DATA="$(mktemp -d)"
git clone --no-checkout --filter=blob:none https://github.com/google-deepmind/bbeh.git "$DATA/bbeh"
git -C "$DATA/bbeh" checkout --detach 80d12ca916b7158f22293fcf3144f4d3d854d4be
curl -fLsS https://raw.githubusercontent.com/asappresearch/abcd/6b8700ce67c6b37b062dd7a60abc76d7ef832a97/data/abcd_v1.1.json.gz -o "$DATA/abcd.gz"
python3 -m evidence.verify --bbeh "$DATA/bbeh" --abcd "$DATA/abcd.gz"
```

You can pass either option alone. With both, expect `"replayed_and_regraded": ["bbeh50", "abcd"]`. A mismatch stops the check. The script checks upstream hashes, reconstructs request bodies, replays local decisions, then compares all grades. It runs the SHA-256-pinned BBEH evaluator without its examples. ABCD compares exact inventory labels against the first delexed turn's intent. No gold labels, grades or row IDs are passed to the OS1 solver. This is a replay with previously visible outcomes, not a new gold-blind evaluation.

**What you can audit:** The saved texts, label decisions, gains, losses and token arithmetic. You cannot authenticate an earlier provider call from a file hash, reproduce hidden sampling state or infer real-world improvement from this cohort. For an independent trial, choose unseen inputs before invoking either arm, freeze a grader and keep both failures and wins. [Instructions for your own paired check](../docs/agents.md#c-test-your-own-work).

## Provenance

[Protocol, model settings and SHA-256 pins](protocol.json) · [File checksums](SHA256SUMS) · [Runtime used for the original replay](https://github.com/effacermonexistence/OS1/tree/c54bb3c3cad76414764c31db3cbb26e1198b9168)

- BBEH: [Google DeepMind, BigBench Extra Hard](https://github.com/google-deepmind/bbeh/tree/80d12ca916b7158f22293fcf3144f4d3d854d4be), © 2025 Google LLC. [Upstream licensing](https://github.com/google-deepmind/bbeh/blob/80d12ca916b7158f22293fcf3144f4d3d854d4be/README.md#license-and-disclaimer): software Apache 2.0, other materials [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Public question indices are zero-based. Row IDs, model replies, routes and comparisons are additions; dataset files and answer keys are not bundled.
- ABCD: [ASAPP Research, Action-Based Conversations](https://github.com/asappresearch/abcd/tree/6b8700ce67c6b37b062dd7a60abc76d7ef832a97), [upstream license](../ABCD-LICENSE.txt). The 100 conversations include 50 from dev and 50 from test. This is a prefix classification diagnostic, not an official full-split score.
- Request hashes use UTF-8 JSON, sorted keys, compact separators and no ASCII escaping. Text hashes are over original UTF-8 bytes. The evidence folder is for reviewers; it is not installed as model context.
