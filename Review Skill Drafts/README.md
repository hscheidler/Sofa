# Focused review skill drafts

These are drafts, not installed skills. Each directory contains a standalone
`SKILL.md` with agent-skills-style metadata. Move or install selected skills
only after checking the target agent's discovery rules.

The skills review either bounded existing systems or proposed changes. They
divide the guidance in [Code Review.md](../Code%20Review.md) into focused
perspectives; no single skill claims to cover the entire system. They are
review instructions, not proof that a system is safe or correct.

## Choosing and combining skills

For an existing-system review, choose a bounded target: for example, one API
and its known consumers, one class, one protocol, one user command, or one
build-to-deployment path. For a PR or other proposed change, start with
[review-change-coordinator](review-change-coordinator/SKILL.md), identify the
base and head, and map affected behaviors and neighboring code.

Choose the perspectives that matter for the target or change. Give each
reviewer its assigned scope, relevant constraints, and focused skill. For a
change review include base and head and relevant requirements. Independent
perspectives may run in parallel; the coordinator combines findings and
coverage gaps. Sharing a boundary is deliberate, not a requirement to repeat
the whole trace. The diff is a starting point, not the limit of investigation.

| Perspective | Skill | Main boundary |
|---|---|---|
| Change coordination | [review-change-coordinator](review-change-coordinator/SKILL.md) | Base/head, routing, attribution and coverage |
| Functional behavior | [review-behavior](review-behavior/SKILL.md) | Requirements and observable outcomes |
| Architecture and change | [review-architecture](review-architecture/SKILL.md) | Responsibilities, information hiding, change propagation |
| State and resources | [review-state-resources](review-state-resources/SKILL.md) | Invariants, concurrency, ownership, lifecycle |
| Readability | [review-readability](review-readability/SKILL.md) | Comprehension, local organization and comments |
| Performance | [review-performance](review-performance/SKILL.md) | Workload, efficiency, contention and measurement |
| Error handling | [review-error-handling](review-error-handling/SKILL.md) | Error propagation, cleanup and recovery |
| Documentation | [review-documentation](review-documentation/SKILL.md) | Accuracy, usefulness and coverage |
| Data and durability | [review-data-durability](review-data-durability/SKILL.md) | Formats, persistence and crash recovery |
| Security attack surface | [review-security-attack-surface](review-security-attack-surface/SKILL.md) | Assets, exposure, threats and security configuration |
| Security access control | [review-security-access-control](review-security-access-control/SKILL.md) | Authentication, authorization and isolation |
| Security input handling | [review-security-input-handling](review-security-input-handling/SKILL.md) | Untrusted sources, sensitive sinks and injection |
| Security memory and concurrency | [review-security-memory-concurrency](review-security-memory-concurrency/SKILL.md) | Memory safety, races and time-of-check/time-of-use |
| Privacy | [review-privacy](review-privacy/SKILL.md) | Personal data lifecycle, use and effects on people |
| Test evidence | [review-test-evidence](review-test-evidence/SKILL.md) | Tests, assertions, coverage gaps |
| API consumer fit | [review-api-consumer-fit](review-api-consumer-fit/SKILL.md) | Consumer tasks and usage |
| API contract | [review-api-contract](review-api-contract/SKILL.md) | Misuse resistance, semantics and evolution |
| Component design | [review-component-design](review-component-design/SKILL.md) | A class or component and its neighbors |
| Protocol contract | [review-protocol-contract](review-protocol-contract/SKILL.md) | Messages, state transitions and compatibility |
| Protocol resilience | [review-protocol-resilience](review-protocol-resilience/SKILL.md) | Retries, partial failure and recovery |
| User journey correctness | [review-journey-correctness](review-journey-correctness/SKILL.md) | Intent, authorization and business rules end to end |
| User journey recovery | [review-journey-recovery](review-journey-recovery/SKILL.md) | Side effects, partial completion and user outcomes |
| Build reproducibility | [review-build-reproducibility](review-build-reproducibility/SKILL.md) | Inputs, environments and quality gates |
| Build supply chain | [review-build-supply-chain](review-build-supply-chain/SKILL.md) | Build trust, credentials and artifact integrity |
| Release and recovery | [review-release-recovery](review-release-recovery/SKILL.md) | Deployment, migrations and rollback |
| Production operations | [review-production-operations](review-production-operations/SKILL.md) | Reliability, observability and incident response |

Example: for an API review, assign consumer fit to one agent and contract to
another; add security, state, or test evidence as separately scoped reviews
when applicable. For a user command, split correctness from recovery. For a
release pipeline, split build reproducibility from supply chain and release
recovery. Select all applicable perspectives to claim comprehensive coverage;
running a pair alone does not establish it.

For a security review, start by mapping the attack surface, then apply the
access-control, input-handling, and memory/concurrency perspectives to relevant
paths. Also consider the build supply chain and other attack surfaces revealed
by the threat model. Report exclusions and unknowns: these drafts are not an
exhaustive security standard or a certification. Privacy is a separate review
of data processing and its effects on people, including authorized uses; select
it independently of security.

The skills describe generic review techniques, not project-specific policy.
Provide project conventions and requirements in a separate, focused task brief
or project-specific skill. Do not assume a convention applies merely because
the system uses a particular language or framework.

## Common task brief

Supply each agent with the target, version or deployment, relevant
requirements and constraints, known entry points and neighboring components,
available evidence, and any exclusions. Include a time or investigation
budget if desired. If an important requirement or external consumer is
unknown, the agent should record that limitation rather than invent it.
For change reviews, also supply the base and head revisions, change intent,
and affected paths or scenarios. Attribute findings to the change, including
newly exposed existing defects; list unrelated pre-existing risks separately.
Record unavailable baseline evidence instead of assuming a regression.

Each skill produces a compact coverage ledger: its scope, what it checked, and
its evidence gaps. The coordinator merges ledgers, reconciles findings that share
a `signature`, and lists unreviewed perspectives and evidence gaps.

## A review decides

Every review ends in a decision, not in a report: **LGTM** for this change, or
**reject** naming the findings that cause it. A review that ends in prose has no
effect on the graph, and a review loop with no decision cannot be shown to
converge (§Goedel's Law: convergence needs a machine-verifiable definition of
done). The decision is the coordinator's: it merges the perspectives, not the
reviewers' — a reviewer that found something bad but was outweighed still
contributed evidence.

Rounds converge or they escalate. A rework round re-checks the open finding
signatures; when a round finds no finding worse than the ones the previous round
opened, the review is done. A round that finds **worse** findings than the
previous one escalates to the human gate rather than looping again, because each
correction costs and an improving-finding sequence never ends. The combined `verify_rounds_max` from the risk and
severity effects caps those rounds. `blocked` — a required
perspective or its evidence was unavailable — goes to the human gate, never to a
pass and never to a second attempt, since the same gap would repeat.

How many reviewers run and which perspective each takes is process data, not
skill code: the profile resolves `review_perspectives`, `review_extra_perspectives`
and `reviewers_max` from the risk and severity effects, and the runner starts one
reviewer agent per perspective with its own model, budget and permission limits. A
skill cannot start agents; the coordinator skill only merges what the runner hands
it, by `signature`.

Findings are records, not prose: each perspective reports them against the finding
contract in [Process Definition.md](../Process%20Definition.md) (§2 Finding records),
with `id`, `signature`, `location`, `attribution`, `scenario`, `expected`,
`observed`, `evidence`, `impact`, `likelihood`, `evidence-strength`, `source-trust`,
`severity`, `disposition`, `owner` and `fix`. Merging by `signature` rather than by
text is what keeps two perspectives on the same code one finding, and what stops a
rework round from reading a restated finding as new work. A finding's severity is the
project's severity level matched from `impact` and `likelihood` in the stated
environment; unknown likelihood keeps severity unknown. `evidence-strength` is how
firmly the reviewing agent established the finding about the code it examined;
`source-trust` is how much a reporter's claim is trusted before it is confirmed in
the code. Neither is a severity, and neither is ever a pass. Code locations are `path`
plus base and head ranges, precise where available.

## Evaluate rather than assume

There is no research-backed universal maximum number of review instructions.
The [Lost in the Middle](https://arxiv.org/abs/2307.03172) experiments studied
retrieval from long contexts, not software-review checklists.
[IFScale](https://arxiv.org/abs/2507.11538) studied keyword-inclusion
instructions, not review quality. Both motivate testing focused prompts but
do not prove a specific split or agent count will work best.

Compare these drafts on representative bounded reviews with known findings:
run the same target with a combined checklist and with separate perspectives;
record confirmed findings, false positives, missed cases, coverage gaps,
context use, time, and cost. Include cases whose evidence lies across
boundaries. Repeat with the models and orchestration actually used. Merge
skills or split them further based on results.

For change reviews, include known regressions, deleted safeguards, newly
exposed pre-existing defects, unrelated pre-existing defects, and affected
unchanged callers. Check attribution and locations as well as finding quality.

Skill wording itself is a design choice with evidence. State the behaviour to
produce, not the behaviour to avoid; keep a prohibition only where the model has
a default toward the act or the act is a safety boundary, and always pair it with
the positive alternative. The guideline and its research base are in
[Process Skill Drafts/README.md](../Process%20Skill%20Drafts/README.md#negative-direction).

The review-domain sources remain in [Code Review.md](../Code%20Review.md).
For additional security and privacy guidance, see the
[OWASP Secure Code Review Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secure_Code_Review_Cheat_Sheet.html)
and [NIST's privacy engineering introduction](https://csrc.nist.gov/pubs/ir/8062/final).
