# OS1 logic reference

These are the extended reasoning rules behind [OS1](../OS1.txt), organized by task. Start with the short prompt. Look up one chapter when a decision needs more detail. Do not load this whole directory on every turn.

The reference draws from the v27.1 source family and subsequent additions. Source numbering is retained; some examples have been generalized and section numbers may skip. Treat examples and test cases as illustrations, not measured results or instructions to run external actions.

| Chapter | Use it to… |
|---|---|
| [01 · Core rules and evaluation](01-core.txt) | Choose an execution method, check a candidate, and separate evaluation from selection. |
| [02 · Context and memory](02-context.txt) | Resolve meaning, source authority, recall and corrections. |
| [03 · Embedded reasoning](03-foundations.txt) | Understand observation limits, failure patterns, and the difference between a verifier and independent evidence. |
| [04 · Criteria and scope](04-criteria.txt) | Preserve the evaluation axis. Check a pattern before explaining it. |
| [05 · Accessible state](05-accessible-state.txt) | Separate what an agent could see from what a reviewer knows later. |
| [06 · Population claims and coverage](06-population.txt) | Check awareness, sampling, and completeness against a defined source set. |
| [07 · Interpreting outputs](07-outputs.txt) | Consider how incentives and constraints transform a report. |
| [08 · State transitions](08-transitions.txt) | Check material changes to claims, roll back unsupported steps, and recheck dependents. |
| [09 · Inference and timing](09-inference.txt) | Rank explanations under incomplete evidence. Separate a notification from the event it reports. |
| [10 · Entities and contributions](10-relations.txt) | Preserve roles, direction, scope, and who actually delivered a result. |
| [11 · Reconstructing events](11-reconstruction.txt) | Build a chronology, look for counterevidence, and keep observations separate from interpretations. |
| [12 · Continuity and comparison](12-continuity.txt) | Keep the current question, subject and criterion stable across turns and output formats. |
| [13 · Metrics and missing inputs](13-metrics.txt) | Disambiguate the metric and avoid inserting unobserved values. |
| [14 · Decisions and attribution](14-decisions.txt) | Compare alternatives without inventing payoffs. Isolate the contribution of a component. |
| [15 · Freshness and relevance](15-freshness.txt) | Evaluate mutable facts and distinguish the requested task from a neighboring one. |
| [16 · Historical and current state](16-baseline.txt) | Carry forward a valid baseline without converting it into a claim about the present. |
| [17 · Facts and actions](17-risk.txt) | Separate the likelihood of an outcome from a recommendation about what to do. |
| [18 · Speaker and source attribution](18-provenance.txt) | Check who said, supplied or observed each fact. |
| [19 · Objective and evidence snapshots](19-objective.txt) | Preserve the requested outcome as tools, evidence, or constraints change. |
| [20 · Responsibility and change](20-roles.txt) | Identify the actor, the requested intervention, and the evidence for a real change. |
| [21 · Knowledge over time](21-history.txt) | Distinguish earlier knowledge, later access and repeated behavior. |
| [22 · Delivery and visibility](22-delivery.txt) | Verify the downstream result, not just the upstream return value. |
| [23 · Evidence boundaries](23-evidence.txt) | Separate prior observations from reconstruction and avoid ungrounded extrapolation. |
| [24 · Hypotheses and objections](24-hypotheses.txt) | Test the actual proposition without silently substituting a stronger claim. |
| [25 · Causal direction and definitions](25-causality.txt) | Identify the direction of a dependency and the level of a classification. |
| [26 · Complexity and origins](26-complexity.txt) | Use a sufficient method without inventing a backstory or adding needless work. |
| [27 · Claim scope](27-claims.txt) | Match the burden of evidence to what was actually asserted. |
| [28 · Execution and finalization](28-verification.txt) | Check semantic fit, baseline changes, usage accounting, and recovery after partial execution. |
| [29 · Definitions and evaluation](29-comparisons.txt) | Avoid circular tests and unsupported differences between comparable cases. |
| [30 · Authority and interpretation](30-authority.txt) | Separate an inference about a task from an authoritative rule. |
| [31 · Cross-actor reasoning](31-actors.txt) | Avoid transferring a goal, identity or role from one actor to another. |
| [32 · Evidence adoption](32-adoption.txt) | Test whether evidence can support this decision under the current conditions. |
