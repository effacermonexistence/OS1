# OS-1 benchmark evidence: Django 13128, Luna Medium

**One post-development diagnostic pair.** On SWE-bench Verified instance `django__django-13128`, a native arm and an OS-1 471 arm used the same **reported GPT-6 Luna model and Medium reasoning effort**, the same benchmark task and user-request hash, and the same recorded grading procedure. Both patches passed the checked Django suites. External model-token volume (reported input including cache reads plus output) was **1,863,423 → 430,620 (−76.89%)**. This is not a general benchmark score or an isolated OS-1 causal estimate.

| Metric | Native | OS-1 471 |
|---|---:|---:|
| External input plus output tokens | 1,863,423 | 430,620 |
| External tokens excluding cache reads | 185,970 | 26,880 |
| First input tokens | 180,881 | 21,032 |
| Model responses | 10 | 15 |
| Fail-to-pass | 7/7 | 7/7 |
| Pass-to-pass | 134/134 | 134/134 |
| Recorded elapsed time | 87.761 s | 112.363 s |
| Supplementary local reading meter (reported separately) | 0 | 1,213 |

## What matched, and what did not

- Matched **reported model and reasoning effort**, task, source revision, requested speed, and tested outcomes on this item. This was one pair on a previously examined issue, not a fresh holdout.
- Observed thread-tier metadata differed (native `default`, OS-1 `priority`); **effective service speed was not verified to match**, and network permissions differed. Input scaffolding and route behavior differ. The original contract's stricter tier condition did not pass.
- Excluding cache reads is separately reported, **not** a pricing formula. Subscription quota/debit was not measured. Reasoning tokens are part of output, not added to total a second time. Runtime elapsed time was **28.03% higher** in the OS-1 arm.
- This package checks consistency of exported evidence; it does not authenticate provider billing or rerun the hosted experiment. OS-1 471 is identified in the record; the public OS1 repository's installation is a separate artifact and is not represented as the exact measured deployment.

## Inspect and verify

- Open [report.html](report.html), or read [comparison.csv](comparison.csv), [per-response.csv](per-response.csv) and [tests.csv](tests.csv).
- [verification.json](verification.json) records matched settings, known differences, seal/grade chronology and patch hashes; [evidence/](evidence/) contains both patches, test scoring, usage, original contract and the supplemental local meter.
- On Python **3.9+**, extract the archive and run `python3 check.py` from its directory. No model call, API key or network access is required for that verifier.
- [PUBLICATION.json](PUBLICATION.json) records the public-export transformation. Internal receipt identifiers and private execution state are not part of the public kit.

Upstream source: [Django at 2d672224](https://github.com/django/django/tree/2d67222472f80f251607ae1b720527afceba06ad) · [Django license](UPSTREAM-DJANGO-LICENSE.txt) · [SWE-bench Verified](https://www.swebench.com/verified.html).
