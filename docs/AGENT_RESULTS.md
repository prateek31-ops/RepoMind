# Local assistant evaluation and benchmark

## Phase 6.5 comparison

[Cases frozen in 4824f83](../evals/quality-v1.json) cover 12 direct, eight cross-module, six issue and six absent questions on portal and project. Both synthetic repositories were used for retrieval work. These questions were separate from agentlab development and are now regression cases. One sequential pass per arm in repomind-p6 used the same local 0.5B Q4_K_M, snapshots and questions. The first arm used the old worker. The last two share generation and validation. See [replay](TESTING.md).

| Measure | [v2 agent](../evals/quality-before.json) | [v3 single](../evals/quality-single.json) | [v3 agent](../evals/quality-agent.json) |
| --- | ---: | ---: | ---: |
| Completed / answered of 32 | 32 / 20 | 32 / 21 | 32 / 21 |
| Automatic criteria / 26 | 4 | 18 | 20 |
| Issue proxy / 6 | 0 | 3 | 4 |
| AI factual review / 26 | 5 | 15 | 17 |
| Required locations in context / cited of 38 | 37 / 21 | 36 / 27 | 38 / 28 |
| Citations covering a label / resolved | 19 / 20 | 27 / 29 | 28 / 30 |
| Correct abstentions / all abstentions | 6 / 12 | 6 / 11 | 6 / 11 |
| Tool calls / mean per case | 234 / 7.31 | 64 / 2.00 | 89 / 2.78 |
| End-to-end p50 / p95 seconds | 5.26 / 10.74 | 3.97 / 6.56 | 3.98 / 6.22 |

I reviewed the displayed answers as the implementing AI, without independent human validation. Credit requires an answer to the question with no material false statement. Exact expressions count. For issues require the relevant rejection condition, exception and plausible action and test. Pass IDs for v2 are 3, 4, 6, 9, 27. Single passes 1, 3-9, 12-14, 18-20, 27. Agent adds 17 and 30. For q4 the expression supplies the status range. For q30 the agent explains conversion but cites only the formatter. I rejected q2 (case folding described as lowercasing), q11 (conflates pre-discount amount with subtraction), q15 (items per page versus page count) and q29 (missing tax formula). q16 and q21 miss fetchProfile. q22 withholds on conflicting error evidence.

All citations resolved. Label overlap cannot prove entailment. Automatic matching includes quoted observations, so it can credit misleading prose. Each revised arm kept model prose on only 14 answers. Three were source only and four were static issue hypotheses with templated advice. All arms abstained on all six negatives. Five answerable cases still lost in v3.

Counting each required path and line once per question gives 0.16, 0.56 and 0.43 locations per call respectively. The v3 agent retained three locations absent from its first search (v2 lacks initial IDs), two more overall than single at 25 extra calls. Single is cheaper. Small fixed-order samples, warm caches and concurrent host load preclude general latency or model accuracy claims. Historical dashboard data below is unchanged.

Original comparison measured on 2026-12-14. [Frozen cases](../evals/agent-held.json) · [raw comparison](../evals/phase6-held.json) · [resources](../evals/phase6-resources.json) · [recovery](../evals/phase6-recovery.json) · [commands](TESTING.md).

## Resumed agent replay · 2026-12-15

The [new run](../evals/phase6-agent-replay.json) used the worker at `fc76ccb`, policy evidence-v2, the 384 MiB worker limit and the same local models, cases, commit and decoding settings. It ran after the live integration suite with warm services, before the Redis outage and browser tests. It repeats the agent arm only. These questions had already been seen. Use this as a regression comparison. The original evidence-v1 comparison below remains frozen and powers the browser dashboard.

All 12 runs completed and all 84 tool calls succeeded. The eight generated answers and four abstentions matched the earlier agent output. All eight citations resolved and covered a required anchor. Five of eight answer checks passed, with one of two issue proxy passes. Abstention precision and recall were both 4/4. The two separate security cases returned 422 and 404. The source review below still applies. There is no measured improvement in model accuracy.

The worker independently identified three possible failure branches. For both investigations the first branch matched the reported error and required location. The refund lead points to fees.py lines 5–6. A second lead in orders.py does not match that error. The viewer lead points to orders.py lines 5–6 and links the matching can_ship declaration in access.py. These additional observations are outside the generated answer score. They help check the model's proposed causes against source, including the existing permission check it overlooked.

| Replay measurement | N | p50 | p95 |
| --- | ---: | ---: | ---: |
| Admission to terminal state, ms | 12 | 5566.85 | 11986.26 |
| Tool, ms | 84 | 29.81 | 116.92 |
| Search, ms | 20 | 86.76 | 195.27 |
| Generation, ms | 8 | 3520.25 | — |
| Worker first token, ms | 8 | 1518.18 | — |
| Decode tokens per second | 8 | 21.25 | — |

Input ranged from 143 to 266 tokens and output from 27 to 165. Conditions and sample sizes preclude attributing latency changes to the policy or memory limit.

## Design and limits

The new [Parcel desk fixture](../evals/agentlab.json) has ten authored files. Its immutable Git commit is 5387ae6a28fa6079a6f29ea3dbfa0929d326cb34. No imported code ran. Three [development questions](../evals/agent-dev.json) informed prompt wording and overlap removal. The [first run](../evals/phase6-dev.json) missed the subtraction in refund. The [second](../evals/phase6-dev-v2.json) described the subtraction but repeated the guest checkout symptom. The frozen comparison uses the second policy. The questions are disjoint across splits, the source corpus is shared. No held-out tuning. These results provide no evidence of generalization to large projects.

[The runner](../evals/runners/agent_eval.py) authenticates through the local web proxy, publishes the pinned index and submits the same twelve tasks sequentially per strategy with one worker and one model slot. Two additional checks run once. The instruction override returned 422 and a different account received 404. The notes file contains adversarial text. No raw prompts, credentials, source bytes or private repository answers are exported. Saved rows contain synthetic responses, evidence coordinates and hashes, sanitized execution events and label matches. [Replay tests](../tests/test_agent_metrics.py) verify case identity, source hashes, grades and the shipped summary.

All strategies start with vector retrieval and the same bounded context and sufficiency policy. Retrieval stops there. Single-pass adds one generation. Agent allows iterative reformulation, exact lookup, source and graph inspection. The model revision, case SHA-256, seed 42, temperature 0 and 180-token ceiling appear in the report. Additional controls and artifact identity are in [ADR 0010](decisions/0010-assistant.md). There was one observation per strategy and task. Cache warming, background services, health probes and CPU contention affect timings.

| Held metric | Retrieval | Single-pass | Agent |
| --- | ---: | ---: | ---: |
| Terminal completed | 12/12 | 12/12 | 12/12 |
| Mean required anchor coverage on eight answerable tasks | 100% | 100% | 100% |
| Published answers including investigations | 0 | 9 | 8 |
| Automated answer checks passed | — | 5/8 | 5/8 |
| Coordinates verified independently through source endpoint | — | 9/9 | 8/8 |
| Cited range includes at least one required anchor | — | 8/9 | 8/8 |
| Failed anchor or text checks among answers | — | 4/9 | 3/8 |
| Issue proxy passes | — | 1/2 | 1/2 |
| Abstention precision | 3/3 | 3/3 | 4/4 |
| Abstention recall | 3/4 | 3/4 | 4/4 |
| Successful tools | 24/24 | 24/24 | 84/84 |
| Mean calls per task | 2 | 2 | 7 |

Coverage averages the fraction of required file and line anchors in each context. Answers must include a valid citation overlapping an expected anchor and match every case regex in the summary. The investigation proxy additionally looks for nonempty correction and test fields. Exact coordinate checks compare commit, snapshot, path, source slice and SHA-256. Unsupported content is assessed separately below. Negatives are missing identifier, unrelated request, conflicting declarations and poisoned documentation. Precision counts correct abstentions among all abstentions and recall among all negatives. Only the agent detected both conflicting declarations. It did not improve the automated answer score. The tiny fixture saturated context coverage for all strategies.

## Claim review

This is a source comparison by the implementing AI, without independent human grading. The eight shared summaries matched across both generative strategies. The issue suggestions also matched. Numeric metrics above are deterministic proxies.

| Case | Source comparison |
| --- | --- |
| price | Correct multiplier 3 |
| class | In-memory description is broadly consistent but omits the required rows lookup by tracking key |
| permission | Roles correct. Invents a class relationship. can_ship is a free function |
| retry | Correct configured limit 4 |
| flow | Correct ordering, misses the distance calculation across modules |
| design | Correct guard before fee computation |
| refund | Repeats symptom, proposes an existing guard and suggests an unrelated checkout test |
| denied | Incorrectly says permissions are unchecked. The guard rejects viewers and checkout raises the exception. Suggested test assigns it to the wrong function |
| ambiguous | Single-pass returns 90 and omits the conflicting 300. Agent abstains |

Only three shared answers fully address their questions without an evident factual problem in this review. Two are incomplete, one adds a false relationship and neither issue response supplies a dependable diagnosis. The single additional answer ignores conflicting evidence. Both generated investigations should be treated as drafts despite passing structured validation. All 17 held model completions were structurally accepted. That establishes format reliability on this sample only.

## Timing and memory

Nearest rank in milliseconds, p50 / p95. Suppress p95 for fewer than ten observations. At twelve samples p95 is the maximum. Run duration is server admission through terminal state including relay and queue delay. Tool times include model embedding when applicable and exclude checkpoint saves and reassessment. First token is measured inside the worker from the beginning of tokenization to first generated content. Browser fragments wait for validation.

| Metric | Retrieval | Single-pass | Agent |
| --- | ---: | ---: | ---: |
| Run, 12 each | 1737 / 2672 | 4352 / 13606 | 4276 / 12460 |
| Tool, 24 / 24 / 84 | 72 / 199 | 75 / 213 | 46 / 189 |
| Search, 12 / 12 / 20 | 131 / 272 | 98 / 463 | 76 / 260 |
| Generation p50, 9 / 8 | — | 3856 | 2979 |
| First token p50 | — | 1785 | 1835 |
| Decode tokens per second p50 | — | 18.41 | 21.07 |
| Input / output token ranges | — | 143–262 / 27–165 | 143–266 / 27–165 |

The 491,400,064-byte artifact took 30.67 seconds from starting Compose to healthy, including hash verification. Docker stats reported 189.4 MiB initially idle and 429.5 MiB after use. The generator cgroup peak including cache reached 609,751,040 bytes (581.5 MiB) over startup, development and held runs. Current cgroup usage after held was 567,521,280 bytes. Docker stats discounts reclaimable cache and the two measures differ. The isolated worker reached its original 320 MiB cap with 247 memory.max events and no OOM kills. The final worker cap is 384 MiB for additional headroom during Celery health probes. Timing observations precede that change. The main Phase 5 stack remained up during measurement.

The [interruption run](../evals/runners/agent_recovery.py) cancelled a generating job in 206.8 ms to durable acknowledgement. No answer appeared later. Stopping only the test generator led to two unavailable attempts and a failed state after 15.37 s without a result. Restart to API-reported readiness took 50.61 s. A fresh run answered in 9.03 s. Native work can continue briefly after cancellation acknowledgement. Separate deterministic tests inject provider timeout, deadline expiry and an expired job lease and verify stale-writer rejection.
