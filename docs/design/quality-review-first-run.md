# Quality review first run — grouped daily perspectives for `runner`

**Status: completed** at **2026-12-20T04:41:00Z**.

Run item: `sofa-03257ef9ed15e05e380a34a8069614c4` (`quality-review-scan.rank-quality-areas`,
started `2026-12-20T04:15:06Z`, completed `2026-12-20T04:41:00Z`, timeout `9600s`).
Heatmap snapshot: revision `f80fa52cec3b…`, generated `2026-12-20T02:57:34Z`.
Component: `runner` (lowest composite score `0.0`, rank 13).

This was the first execution of the grouped schedule: one daily run reviews all 14
component/class/function/file perspectives for the next lowest-quality component instead of one
perspective per day.

## Perspective results

Times are UTC from `.sofa/quality/review-state.json`; duration is from the previous completion
(first duration measured from the run start at `04:15:06`).

| Perspective | Level | Completed | Duration | Filed | Reused | Leads |
|---|---|---|---:|---:|---:|---:|
| `review-behavior` | component | 04:16:44 | 98s | 5 | 2 | 0 |
| `review-component-design` | component | 04:19:23 | 159s | 8 | 2 | 0 |
| `review-state-resources` | component | 04:20:48 | 85s | 3 | 2 | 0 |
| `review-data-durability` | class | 04:22:02 | 74s | 1 | 3 | 0 |
| `review-api-contract` | component | 04:24:18 | 136s | 1 | 7 | 0 |
| `review-api-consumer-fit` | component | 04:25:55 | 97s | 2 | 3 | 0 |
| `review-documentation` | component | 04:28:33 | 158s | 1 | 7 | 0 |
| `review-test-evidence` | component | 04:30:01 | 88s | 0 | 5 | 0 |
| `review-readability` | file | 04:32:18 | 137s | 0 | 7 | 0 |
| `review-error-handling` | function | 04:34:38 | 140s | 0 | 7 | 0 |
| `review-performance` | function | 04:36:11 | 93s | 0 | 5 | 0 |
| `review-security-input-handling` | function | 04:37:41 | 90s | 0 | 5 | 0 |
| `review-security-access-control` | component | 04:39:26 | 105s | 0 | 6 | 0 |
| `review-security-memory-concurrency` | class | 04:41:00 | 94s | 0 | 6 | 0 |

Totals: **14/14 perspectives completed**, **21 filed events**, **67 reuse events**, **88 total
finding references**, **21 filed issues**, **0 leads**. Wall time from run start to final
completion: **25m54s** (mean 111s per perspective; max 159s), well inside the configured
`9600s` chore timeout. The 67 reuse events actually preserve **82 distinct
(finding_key, location) pairs** across issue bodies and notes, so the reuse count is not a true
duplicate count (see the location-matcher bug below).

## How well grouping worked

- **All perspectives completed in one run.** The grouped schedule finished all 14 perspectives for
  `runner` in one chore, carrying the same component heatmap snapshot and cumulative review state
  across the run. There were no timeouts, schema failures or dropped perspectives.
- **Deduplication initially over-counted and misattributed findings.** Later perspectives appended
  their findings to earlier issues, e.g. `sofa-325q3k45dnc37cr4` (decompose `dispatch`) has 13
  occurrences, `sofa-6zviskxtkalxb4cq` (stale module docstring) has 33, and
  `sofa-643zwqnffbde64hj` (raw SQL in `_prior_model_session`) has 5. That was not mostly genuine
  reuse: the location matcher used token-subset similarity, and `src/sofa/runner.py:1` is a token
  subset of every `src/sofa/runner.py:<symbol>` location, so findings at `:result`, `:dispatch`,
  `:worktree`, `:issue_detail_suppliers.step_log_tail` and others were appended to the first filed
  issue for the component. Even exact location is not enough inside a large function: `dispatch`,
  `result` and `_remember_research` each accumulated unrelated findings. Most of the 82 distinct
  `(finding_key, location)` pairs are therefore separate findings, not duplicate mentions. The raw
  evidence is preserved in issue notes, but those findings were not filed as separate issues. This
  wake fixed the root cause with `planning.same_location` (exact normalized location equality) in
  `already_filed`, and quality-review dedupe now requires agreeing title and body wording instead
  of reusing solely by location; regression tests cover both cases.
- **`review-test-evidence` was a casualty of both dedupe and prompt truncation.** It filed 0 issues;
  its five reuse events were misattributed to `sofa-6zvis…`: four distinct findings
  (`delivery-gate-untested`, `tree-forward-double`, `dispatch-mock-fanout` and
  `step-log-tail-branches`) plus one duplicate symlink-test finding (`sofa-glwty…`). It did flag
  test-evidence gaps (untested delivery branches, a signature-adaptive double, ambient mock fan-out
  and five refusal/degradation paths), but they did not become separate issues. No generic "low
  test coverage" issue was filed: the perspective skill explicitly says not to equate test count or
  coverage with correctness, and the heatmap's `coverage 0.0737` is smell-scan slice coverage, not
  test coverage.
- **The zero-score test-structure family was invisible to the reviewer.** The component prompt
  passed `observations[:60]` in snapshot order; for `runner` the 59 architecture/implementation/
  object observations filled the slice, leaving only one of 12 `test-reliability` observations
  (the symlink flaky test) and **zero of 17 `test-structure` observations**. The file bundle had a
  second starvation bug: `MAX_REVIEW_CHARS = 60000` was consumed by truncated `runner.py` (69 KB)
  first, omitting all test files from `Selected file contents`. `review-test-evidence` therefore
  could not review the test-structure/test-reliability evidence that scored 0.0. Fixed with
  round-robin family selection (up to 120 observations, test families prioritised for
  `review-test-evidence`) and fair-share bundle allocation so every selected file gets budget.
- **Intake dedupe also caught semantic duplicates.** Of the 21 quality-review issues, 4 were later
  closed as duplicates by the normal intake dedupe step (`sofa-of3lo5…` and `sofa-3xpdvjf…`
  duplicate of `sofa-z2srvacy…`, `sofa-nm7cz44…` duplicate of `sofa-usvkxqkbf…`, and
  `sofa-glwtyy…` duplicate of `sofa-yvns7sap…`), confirming that grouping + intake handling
  resolves overlapping findings even when the raw titles differ.
- **Some duplicates were still filed before intake dedupe.** The duplicate pairs above are examples:
  two step-taxonomy items, two planning-shim items, two symlink-test items and two delivery-flag
  validator items. During the run the controller moved some issues to `in_progress`, while
  `_find_existing_quality_issue` considered only `open` issues; that race can let a later
  perspective file a duplicate when an earlier issue has already been claimed. This wake changed
  quality dedupe to consider both `open` and `in_progress` quality issues.
- **Controller ingestion started while the review was still running.** New quality issues entered
  intake immediately in parallel with the remaining perspectives; the grouped run still completed
  cleanly, and the intake dedupe step handled four overlaps. If filing bursts become a problem,
  collecting all perspective results for a component before filing would make dedupe fully
  deterministic in-memory.

## Root causes found and fixed this wake

- **Component review prompts dropped the test smell families and starved test files.** The fixed
  first-60 observation slice hid all 17 `test-structure` and 11 of 12 `test-reliability` runner
  observations, and the 60 KB file bundle was consumed by truncated `runner.py` before any test
  file. Fixed by balanced observation selection (`_select_review_observations`, 120 max with
  test-family priority for `review-test-evidence`) and fair-share budget allocation in
  `_review_files_bundle`; tests assert the test-family observations and test file contents reach
  the prompt. The swallowed test-evidence findings and the test-structure/reliability observations
  were backfilled as refactoring issues for the runner component:
  `sofa-rx4pykxm3rbxxcwo`, `sofa-x5xnitfhcyuuhhqe`, `sofa-lnrevn3caygpa3on`,
  `sofa-slrafc7qssnp6mjr`, `sofa-525i6ktqmsumgq62`, `sofa-4xwfg5nurwsqs43i`,
  `sofa-d72jcbgfdbwgpjhh`, `sofa-yqk67vgpnz34owrc`.
- **Location-based dedupe collapsed distinct findings in the same file.** `planning._similar`
  treated any shorter location token set as contained in a longer one, so an origin at
  `src/sofa/runner.py:1` matched every symbol location in `runner.py`. Even after exact location
  matching, multiple unrelated findings in `dispatch`/`result` still shared one location. Fixed by
  `planning.same_location` (normalized location equality) for generic filing dedupe and by making
  quality-review dedupe require matching title and body wording; regression tests cover
  line-vs-symbol, symbol-vs-symbol and same-location-distinct-finding cases.
- **Referee criteria amendments were rejected by the runner's generic criteria validator.** The
  validator assumed every `criteria` array was an acknowledgement/verdict (`id/evidence` or
  `id/verdict/evidence`) and rejected the referee's replacement criterion definitions
  (`id/kind/check/expected/artifact`). Referee steps `sofa-428e…` and `sofa-a84e…` looped on
  `invalid amended criteria: invalid criterion: C3-inventory-parity` / `C1`. The runner now validates
  the definition shape for `referee` responses, and the referee prompt states the required
  criterion-fields shape.
- **Corrections amended commits after they had already been published.** Six held tasks had local
  heads diverged from their PR branch heads because a post-review correction rewrote the published
  implement commit; the plain fast-forward push was then rejected as non-fast-forward. The implement
  step now amends only an unpublished implement commit, and makes a fast-forward child commit once
  a PR head is recorded.

## Recommendation

Keep the grouped daily schedule. It produces one coherent evidence bundle per component and
completes in under half an hour. The location-matcher fix removes the false reuse that obscured
distinct findings in this first batch; future runs should file separate issues for distinct cited
locations and now receive balanced test-family observations and fair-shared file contents. The
runner test-evidence findings and zero-score test-structure/test-reliability observations were
backfilled as issues. Continue watching for concurrent intake-claim duplicates and
same-perspective repeated reuse.
