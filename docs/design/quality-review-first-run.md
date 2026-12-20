# Quality review first run — grouped daily perspectives for `runner`

Status as of **2026-12-20 04:32 UTC**: **in progress**, 8 of 14 perspectives completed.

Run item: `sofa-03257ef9ed15e05e380a34a8069614c4` (`quality-review-scan.rank-quality-areas`,
started `2026-12-20T04:15:06Z`, timeout `9600s`).
Heatmap snapshot: revision `f80fa52cec3b…`, generated `2026-12-20T02:57:34Z`.
Component: `runner` (lowest composite score `0.0`, rank 13).

This is the first execution of the grouped schedule: one daily run reviews all 14
component/class/function/file perspectives for the next lowest-quality component instead of one
perspective per day.

## Perspective results so far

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

Still pending at this snapshot:

- `review-readability` (file)
- `review-error-handling` (function)
- `review-performance` (function)
- `review-security-input-handling` (function)
- `review-security-access-control` (component)
- `review-security-memory-concurrency` (class)

## Grouping and deduplication results (8/14 perspectives)

- 8 perspectives produced **52 finding references**: 21 filed events and 31 reuse events.
- Those 52 references resolved to **21 unique quality-review issues** — a 60% reduction through
  grouping and cross-perspective reuse.
- Reuse across perspectives is working: for example the dispatch-orchestration issue
  `sofa-325q3k45dnc37cr4` was filed by `review-component-design` and reused by
  `review-api-consumer-fit`, `review-state-resources`, `review-api-contract` and
  `review-documentation`; the raw-SQL issue `sofa-643zwqnffbde64hj` and state-resources issues
  were similarly reused by later perspectives.
- All completed perspectives finished in 74–159 seconds (mean ≈ 112s). At that pace the full
  14-perspective batch should finish in roughly 25–28 minutes, well within the configured
  `9600s` chore timeout.
- No perspective has reported `leads > 0`, and no timeout/error is visible in the review state so
  far.

## Observations and follow-ups

1. **Duplicate/overlapping issues still slip through.** `review-behavior` filed
   `sofa-of3lo5omvmayn434` (step taxonomy re-encoded in six places) while
   `review-component-design` filed `sofa-z2srvacy4ffd4lol` (centralize step taxonomy); both
   describe the same refactoring. Similarly `sofa-nm7cz44luympytlc` and
   `sofa-usvkxqkbfj6en7ny` overlap on `_tree_checked_output`/`checked_output` signature sniffing,
   and `sofa-glwtyy4efk2rfg7h` vs `sofa-yvns7sapbpjzy435` both target the same symlinked-source
   worktree test. Tightening cross-perspective identity beyond exact location/title similarity
   would reduce these duplicates.
2. **Same-perspective reuse repeats the same issue ID.** `review-documentation` reused
   `sofa-6zviskxtkalxb4cq` five times and `review-test-evidence` four times in one response;
   `review-api-contract` reused `sofa-nwoa4l7ib5d2xyew` and `sofa-643zwqnffbde64hj` twice each.
   Location-only matching (`_find_existing_quality_issue`) collapses distinct findings on the
   same location into one issue and can append repeated occurrences. Per-perspective
   deduplication of reused IDs (or richer finding identity) would keep the issue notes cleaner.
3. **Deduplication can miss issues that left `open` during the run.** The controller is already
   processing filed quality issues while the daily review continues; `_find_existing_quality_issue`
   considers only `open` issues, so an issue claimed into `in_progress` can be missed and a
   duplicate filed by a later perspective (likely explanation for the symlink-test duplicate).
   Dedupe should consider in-progress quality-review issues too, or filing should wait until the
   component's 14 perspectives finish.
4. **Grouping itself is working.** All completed perspectives ran in one chore against the same
   component context and shared store, making cross-perspective reuse observable and reducing
   repeated full-component context assembly. The remaining risk to watch is the 6 pending
   perspectives and whether any later perspective exposes a timeout or schema failure.

## Status to update on later wakes

The Sofa overnight watch keeps this file current from
`.sofa/quality/review-state.json` and the `metadata.sofa.quality_review` issue records until the
`runner` batch completes, then records the final per-perspective totals and whether the grouped
schedule should be kept or adjusted.
