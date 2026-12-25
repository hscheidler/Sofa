# Sofa - Software Factory

Sofa is the Lights-out Software Factory: a software factory for lights-out agentic programming, configurable for multiple teams and projects. It fixes defects and builds features through Specification driven development. Its input comes from other systems (e.g. issue trackers, requirement databases). Other systems (CI, deployment, operations, customer service, etc.) take over once a code change is merged into the production code base.

## Goals

- Produce the best-quality software the budget allows. The budget limits which tasks are implemented, so the system chooses them carefully. The budget also limits throughput, so we do not architect for maximum throughput.
- Effort is proportional to the complexity and risk of the change. The system skips steps for trivial changes and adds gates to complex ones. Example: fixing a typo in a comment requires neither multiple code reviewers nor a human review; a major design change to a critical component requires several reviews, including human ones.

## Out of Scope for Now

- **Multi-tenancy.** The minimum viable product is one installation for a single project. Serving several teams and projects from one installation is an aspiration: teams and projects are isolated from each other, and the credentials, budgets, work items, project memory, traces and dashboards of one project are not accessible to agents or operators of another unless access is granted. Requirements below that refer to teams or to several projects describe this aspiration.
- **Human-model pairing.** Development in which humans constantly interact with, guide and review a model can handle projects of larger scope and complexity than traditional teams can. It is a different development process from Sofa's.

## Assumptions and Constraints

- Development is cross-platform: Linux, macOS, Windows.
- Projects are long-lived and their code quality matters; they are not single-use prototypes. They pose hard problems in complex code bases.
- A budget constrains development, so the system picks the most impactful changes.
- Model context is limited, and the system actively keeps it small. Too much guidance is no guidance; focus beats completeness.
- User brings their own version control (e.g. git), their own model subscriptions

## Tenets

1. **Models are not malicious.** Like humans, they sometimes make bad decisions, take unacceptable shortcuts and lie about their achievements. Verifying agent output is essential. Verification without consequences is pointless.
2. **Diversity is powerful.** Different backgrounds, experiences, skills and opinions benefit teams of humans and teams of agents. We use the best-suited model for every task and deliberately switch models for verification.
3. **Code quality is essential for long-lived projects.** All our experience with code quality rests on human perception of readability and on the human ability to reason about code. Until we know better, we apply the highest quality bar that human engineers can expect within the budget.([Code Red](https://arxiv.org/abs/2203.04374))
4. **The development tools must evolve with the project.** Any document or setting (agent instructions, process definitions, skills, specifications, documentation, decision thresholds, alarms, expected sensor results, etc.) that is not updated as its environment changes is not merely stale but detrimental. Empirical data drives the system, not hardcoded assumptions.

## Goedel's Law of LLMs

> Every model is capable of producing a mess bad enough that it cannot clean it up.

Even if each individual change to a system looks good, the system can deteriorate into chaos over time. Human code reviews do not scale. To avoid requiring them, we depend on high regression test coverage, strict adversarial automated code reviews and a persistent budget for technical debt (refactoring).

Software is replaced when it is no longer useful or when it becomes a maintenance nightmare. It follows that every successful software system eventually becomes a maintenance nightmare, with or without AI help. Very few avoid it; we need to learn from them. The mechanisms that help human teams succeed also help agents. Agents, like humans under deadline pressure, must be forced to use these mechanisms.

- Without human review, automated tests define the correct behavior of the software. Test coverage and test maintenance are critical to success. SQLite has an exemplary test suite ([How SQLite Is Tested](https://sqlite.org/testing.html)). We review the tests of a component before changing it, to make sure they protect us. Acceptance tests are written by a different agent than the task's implementer.
- Some code smells are introduced when code is created and never go away ([Tufano et al.](https://www.cs.wm.edu/~dposhyvanyk/pubs/TSE'17-BadSmells.pdf)). The tests that define success are equally new, so their protection is weaker than we want. Starting with a good specification avoids implicit assumptions, documents trade-offs and constraints, and allows a thorough review of both code and tests.
- Other code smells arise from the complexity of interactions between components. Behaviors emerge at system level that the architects neither intended nor predicted. Refactoring at function or class level cannot address this, and models have only now become powerful enough to analyze software at this level.
- A clear, machine-verifiable definition of "done" allows the verification loop to converge.
- An agent can hallucinate a solution or cheat by gaming a success metric. A second agent has the goal of detecting this behavior.
- If the balance between defects fixed and defects introduced shifts, the system adjusts its priorities towards less risky changes.

## Nice, but...

- Real testing happens in production. Only there do we get real data, real request timings and the real behavior of dependencies. No integration test or mock can simulate the real world. Sofa has an adapter to get input from CI or production systems to get signals about bad changes. Obviously, the production system can create a defect in the defect input queue. Automatically fixing the production system is not in scope.
- Justin McCarthy suggests keeping at least part of the tests outside the project, so that they cannot be gamed. This resembles the split between training set and test set in model training. From Sofa's perspective this creates two independent projects, the additional test suite then runs in CI and signals failures back to Sofa.
- Code reviews serve purposes other than finding defects, e.g. they transfer knowledge about the system to the reviewer. How do we keep the humans in the loop knowledgeable enough to function? See comprehension debt and cognitive debt. Engineers will have to spend time in the Workbench to research what they need to know.
- Tenet 4 also applies to the model. Sofa might not succeed until the model is retrained immediately, as part of the loop, on failed tasks and missed defects. Also, models are trained to be effective in a back-and-forth with a human; they are not yet well trained to run independently or in a back-and-forth with other models. The industry is changing fast though.

## Terminology

| Term | Definition |
| --- | --- |
| Issue | Requirement or problem that is tracked through the entire factory. It is broken down into several tasks. |
| Task | A complete, self-contained work order for one bounded part of an issue. Its criteria are part of the work order; tasks are not broken into tracker sub-tasks or todo items. |
| Queue | Storage where issues or tasks wait for an agent. |
| Process | Has one or more input queues, one or more output queues and a workflow of steps to transform items from input to output. |
| Step | One run on an issue or task within a process. An inferential step is one prompt given to an agent; it requires a skill and a model. A computational step is a command or script that runs existing software (git, lint, ...). |
| Coordinator | Decides which tasks to work on next and detects stalled or crashed agents. |
| Skill | Instructions that tell an agent what to do and what to consider when performing a step. |
| Agent | A running instance of a coding-agent program that performs one inferential step with a given skill and model. Agents are disposable; the work they did is kept with the issue or task. |
| Model | The language model an agent uses, identified by provider, model name, version and options (e.g. reasoning effort). |
| Project | A code base together with its own configuration of queues, processes, steps, skills, budgets and permissions. One Sofa installation serves several teams and projects. |
| Operator | An internal human (user, product owner) who answers questions, approves gated steps and configures Sofa. |
| Reporter | An external customer, not necessarily human, who files an issue. Anything a reporter writes is untrusted input. |
| Work class | What a work item is: `defect`, `enhancement`, `refactoring`, `ktlo` or `operations`. These five are the canonical vocabulary; only their display names are configurable (localization). A class never encodes a cause or an origin: a CVE, a tool-chain release and a BOM change are all `ktlo` items, and the cause is a label (`sofa:cve`, `sofa:changelog`, `sofa:bom`, `sofa:api-contract`). A class is also never an input channel: any of the five can be filed by an operator, an agent, an adapter or a scheduled producer. |
| Priority | Determines the order in which waiting work is picked up. The scale and the names of its levels are configured per project. The value depends on the importance of the issue or task and on its estimated effort. |
| Impact | How much damage the defect does to the customer's workflow when it occurs: what is blocked, degraded or wrong, and whether a workaround exists. |
| Likelihood | How often the defect occurs: always in normal use, regularly, once in a rare path, or unknown. Never a substitute for impact. |
| Severity | The level the project's severity vocabulary matches from impact and likelihood. Severity is that combination, not a third measurement. |
| Source trust | How much the factory trusts what a reporter claims before it is confirmed in the code: confirmed in the code · reported only · unknown. This qualifies a report; it never qualifies an agent's own reading of the code. |
| Evidence strength | How firmly an agent established something about the code it examined: confirmed by a check that ran · reasoned from the code without running anything · hypothesis. This qualifies the agent's finding; it never qualifies the reporter's claim. |
| Budget | The amount of money or tokens that may be spent. Budgets exist at several levels (see Coordinator). |
| Gate | A point where work waits for something outside the agent: a human decision, a timer, or an external event such as a CI run. |
| Guides | (feedforward controls) - anticipate the agent's behaviour and aim to steer it before it acts. Guides increase the probability that the agent creates good results in the first attempt. From Birgitta Boeckeler, [Harness engineering for coding agent users](https://martinfowler.com/articles/harness-engineering.html) |
| Sensors | (feedback controls) - observe after the agent acts and help it self-correct. Particularly powerful when they produce signals that are optimised for LLM consumption, e.g. custom linter messages that include instructions for the self-correction - a positive kind of prompt injection.|

Queues, processes and steps are configured per project. The processes below are examples that show the minimum that is required. Each team and project defines its own queues, processes, steps and skills.

Display names are configurable. That takes care of localization as well.

## Determining Priority

Priority is derived from the factors below. Each is a subjective estimate, so any aggregate is imprecise and changes as processing the issue yields more information.

- Customer impact or value
- Estimated cost of implementation
- Risk of new defects (complexity of the change)

## Configuration

- Process definitions, skills and project settings are stored as version-controlled text files, so that every change can be reviewed, audited and reverted.
- Configuration is layered: installation defaults, then team, then project. A lower level can import shared process and skill libraries and override parts of them without copying them.
- A process definition supports variables, dependencies between steps (sequential, or parallel and then joined), conditional steps, and loops back to an earlier step with a maximum count.
- Cross-cutting steps (e.g. the common activities below, or a security scan) can be declared once and applied to all matching steps.
- A process definition is validated before it becomes active (unknown settings, references to missing steps, invalid schedules). It can be run in a preview mode that shows the work it would create.
- Configuration changes take effect without a restart. Work already in progress finishes under the definition it started with.

## Work Items and Queues

- Every issue, task and step run has a stable, unique ID. IDs must not collide when several agents create work items at the same time.
- Work items record their relationships: blocking dependencies, parent and child (issue and tasks), discovered-from, related, duplicate-of and superseded-by. Only items without open blockers are offered for work.
- Claiming a work item is atomic, so that two agents never work on the same item.
- An issue stays open until all of its tasks are closed. It then closes automatically, and its status is written back to the external tracker and reported to the reporter.
- Work discovered during a step (e.g. an unrelated defect) is filed as a new issue linked to its origin. It is neither fixed silently nor dropped.
- Work items carry extensible data: estimate, budget, actual cost, and links to pull requests and step runs.
- Every change to a work item is recorded together with who or what made it and when.
- Work state is durable. If an agent or the Coordinator crashes, another agent can continue from the recorded state.

## Common Activities

All inferential steps instruct the agent to perform these activities:

- **Retrospective** (mandatory, sensor): The agent evaluates whether it was given the information and tools to perform the task efficiently. What would make it more efficient? Was the difficulty of the task appropriate for the agent's abilities, or could a cheaper agent have done it? The retrospective is stored in a structured form (fixed fields plus free text) and linked to the step run, so that retrospectives can be aggregated. Open: once enough projects run on the system to feed self-improvement and experiments, retrospectives become probabilistic instead of mandatory.
- **Ask the Expert** (Rubber Duck Design) (optional, guide): When an agent has to make a decision with trade-offs, it posts a summary of the situation to an internal message board. Other models then give input. The Coordinator can also force this when an agent uses too much time or too many tokens on a task. Questions and answers on the message board are stored as a thread on the work item, so that later steps and observers can read them.
- **Ask a Human** (optional, guide): Like asking an expert, but a human gives the input. This requires an efficient presentation of the situation, the possible choices and their consequences. Another agent can prepare this presentation. Waiting for a human blocks only the affected work item, and the agent consumes no compute while it waits. Every question has a deadline and a defined action when the deadline passes: remind, escalate to another operator, take a default choice, or park the item.
- **Hand-over** (mandatory, guide): Each step hands over a structured summary (what was done, what remains, which decisions were taken), so that the next agent does not need the previous agent's full context.

## 1. Processes

Steps are marked where they act as controls:

- **(guide):** The step's output steers a later step before that step acts, e.g. a specification, a plan or "done" criteria.
- **(sensor):** The step observes the result of earlier work and feeds its findings back.
- Unmarked steps perform or route the work.

A step can host several sensors; they are listed below the step. Each sensor reports its own result, which is recorded on the step run, so that dashboards, alarms and experiments can use each signal separately. Outside the steps, the guides are the skills, the project memory, the process definitions and the hand-over summary.

### 1a. External Defects or Enhancements Sanitization

- **Input queue:** Issues from GitHub, Jira or other issue trackers that Sofa does not fully control. Goal: keep this queue empty.
- **Step:** Sanitize external input before anything else. Reject anything that contains prompt injections or malware. 
- **Output queue:** Sanitized issues.
- An adapter per external tracker converts issues into one internal format (ID, title, description, state, labels, blockers, URL) and writes status changes and comments back.
- Sanitization combines deterministic scanners with models. The scanners cover hidden or invisible text, encoded payloads, links and attachments, secrets and personal data.
- Rejected input goes to a quarantine queue together with the reason. An operator can review it and release it.
- Intake is rate-limited per reporter and has its own budget, so that a flood of issues cannot use up the project budget.
- Sanitization does not make content trusted. Text that originates from a reporter stays marked as untrusted in all later steps (see Security). The same applies to attached documents such as log files and crash dumps.

### 1b. External Defect or Enhancement Processing

- **Input queue:** Sanitized issues. Goal: keep this queue empty.
- **Step:** Separate defects from enhancements.
- **Step:** Identify duplicates.
- **Output queue:** External defects.
- **Output queue:** External enhancements.
- Duplicate detection first searches open and recently closed issues by similarity; a model then confirms the match.
- A duplicate is linked to the original issue and closed. Any additional information it contains is added to the original, and the reporter is told.
- Items that are neither a defect nor an enhancement (questions, support requests, spam) are answered or closed with a reason.

### 1c. External Defect Processing

- **Input queue:** External defects. Goal: keep this queue empty.
- **Step (sensor):** Reproduce the defect. Find a minimal scenario that reproduces it. Preferred result: a unit test that fails until the defect is fixed; it then serves as the sensor for the fix. Move unreproducible defects to their own queue. Other defects found during this process are entered into relevant input queue (e.g. if an attached file from an external request is required it needs to go to external input, if all info is generated by the model it can go to internal input).
- **Step (guide):** Classify the defect: severity (based on impact on the customer's workflow and frequency of occurrence), priority, estimated cost to fix. The skill defines what the classifications mean for the project.
- **Step (guide):** Define "done"
- **Step (guide):** Create an implementation plan and generate tasks from those criteria. Record diagnostic gaps found during reproduction as Operations tasks where appropriate.
- **Output queue:** Ready for implementation.
- **Output queue:** Unreproducible defects.
- The generated tasks record the dependencies between them, so that independent tasks can run in parallel and dependent tasks wait.

### 1d. Unreproducible Defects

- **Input queue:** Unreproducible defects. Goal: keep this queue empty.
- **Step:** Interview the reporter to obtain helpful information. If the defect becomes reproducible, return it to External defects.
- **Step:** If reproduction fails, identify improvements in error detection, error reporting, logging, operational metrics, API contract assertions or other diagnostics that give better insight the next time the defect occurs at the customer. An obvious, cheap improvement may be created as a task in the Operations queue; speculative, expensive, or unconfirmed gaps are recorded as file-memory observations for scheduled review instead of forcing a task. Close the issue as unsuccessful.
- No output queue; every issue either returns or closes.
- The interview has a generous time limit. If the reporter does not answer in time, the process continues with the second step.

### 1e. External Enhancement Requests

- **Input queue:** External enhancements. Goal: keep this queue empty.
- **Step (guide):** Understand the customer's problem. The customer may have described a solution to an unspecified problem, but not the problem itself. This can require an interview loop with the customer.
- **Step:** Verify that the problem is within the scope of our project.
- **Step (guide):** Design the best solution to the customer's problem. This can require an interview loop with the product owner.
- **Step (guide):** Classify, prioritize, estimate.
- **Step (guide):** Define "done"
- **Step (guide):** Create an implementation plan and generate tasks (work description, "done" criteria; see the typical agile development process).
- **Output queue:** Ready for implementation.
- A request that is out of scope is closed with an explanation to the reporter.
- Interview loops are gates with a time limit and a defined action when the limit passes.

### 1f. Implementation

- **Input queue:** Ready for implementation, ordered by priority. If it is empty, check upstream queues. An exhausted backlog is healthy idle; work waiting on a known gate, budget or dependency is blocked. Alarm on runnable work that makes no progress, not on normal completion.
- **Input queue:** Rework. Goal: keep this queue empty. Rework has Urgent priority to minimize the amount of unfinished work in progress.
- **Input queue:** Operations. Goal: keep this queue empty.
- **Step:** Create a worktree.
- **Step (guide):** Identify related tasks that the same changes could solve.
- **Step (sensor):** Verify that the current unit tests protect the system against regressions caused by this change. Add tests if necessary. The tests are the regression sensors for the implementation step.
- **Step:** Implementation.

A different model than the implementing one performs the following steps, to prevent a lazy model from cheating. A failed step can loop back to the implementation step. Exceeding the configured maximum of failures triggers the message board or a human.

- **Step (sensor):** Verification of success against the given "done" criteria. Each criterion is a sensor of its own.
- **Step (sensor):** Verification of code quality.
- **Step (sensor):** For defects: once the fix is known, determine which change introduced the defect. If that can be determined, report the blamed change as defective for metrics.
- **Step (guide):** Code review preparation.
- **Output queue:** Pull request.

Requirements:

- Each task gets an isolated workspace that is created by a computational step, reused when the same task comes back as rework, and removed after the task closes.
- Formatting, lint, build and unit tests run as computational steps before any model-based verification. Their output is fed back to the implementing agent. *(sensors)*
- The number of implement-and-verify rounds and of CI rounds per task is limited by a configurable maximum, and that maximum counts only candidate (`work_contract`) corrections. Gateway, provider, timeout, output-contract and guard/test-repair failures never consume it.
- Provider failures are classified separately: pre-inference 429/5xx/connection and timeouts use bounded exponential backoff and defer the item without a retry charge; 401/403/404 configuration faults and 402/credit budget faults fail fast at controller/provider level with a pause and alarm instead of per-item retry. A timeout retires pending requests as interrupted and resumes the same task and durable/logged context.
- Non-load-bearing output fields (retrospective and handover) normalize to safe defaults; model response elements are optional unless the process needs them to decide the step (edits in particular may be omitted or empty when a reply carries the required evidence that head already satisfies the criteria, without inventing filler edits). A missing required field or semantic item gets one more request in the already-open model session to supply it before an output-contract failure defers the step; an explicit "not needed" statement is accepted for an optional element. Prompts, blurbs and step skills state what to produce, what is allowed and what is forbidden; a prohibition appears only for a safety, integrity or ownership boundary or a demonstrated model tendency, paired with its positive alternative. Current sources, the supplied diff and runner-executed results are authoritative; line numbers and ranges in task metadata, criteria, descriptions and prior findings are hints only because parallel tasks move them, so models and validators locate code by path, symbol or quoted content rather than requiring stale line anchors.
- The verification steps check that existing tests were not removed or weakened *(sensor)*: silently weakening or deleting an assertion or coverage is a hard failure. Touchpoint scope and protected/guard-test ownership are guidelines with a documented exception: a task may update an existing protected test or pin, or touch a path outside its planned touchpoints, when it declares the path and reason in its reply's `scope_expansion`; the runner records the expansion on the task, commit and review context so `verify-done` and review judge the enlarged scope for preserved assertion strength. `protect-tests` normally owns new tests/guards and the implementer normally owns production code and new test files; ownership is still derived from guards, the protection commit and the diff the review already sees, with no extra ownership metadata.
- Guards are proven deterministically by running each guard at head and against the implementation reverted to the protection base (differential proof); an exact textual mutation is an optional fast path only and a stale one falls back automatically. Guard/test-only failures use the protection repair path, have no fixed repair budget, never park in `failed-work`, and escalate to a human gate on repeated or non-progressing failure states while preserving the worktree and branch.
- Small observations discovered in the code already being changed may be folded into the task's rework only when they stay within the task touchpoints, do not add public behavior/config/dependency or risk, and fit a strict small-edit budget; otherwise they go to file memory for scheduled review.
- The pull request carries its evidence: test results, a checklist of the "done" criteria, a summary of the changes, and links to the task and its step runs.

### 1g. Pull Request Validation

- **Input queue:** Pull request.
- **Step (sensor):** Risk audit. Verify independently that the actual implementation matches the classified risk (never downgrading it) and select the sufficient subset of review perspectives for that risk, always preserving behavior and test-evidence review.
- **Step (sensor):** Adversarial code review. On failure, send to rework. On repeated failure, trigger the message board or a human. The step hosts these sensors; the list is configured per project:
  - Formatting style
  - Naming style
  - Other style guide rules
  - Legal requirements, e.g. copyright statements
  - Compliance requirements and policies
  - Code quality
  - Best practices
  - Architecture rules (see 1j)
- **Step:** Merge into the project's delivery process. Handle merge conflicts. Close the task as successful.
- **Output queue:** Rework.
- Merges are serialized through a merge queue. Each change is rebased onto the current target and verified again before it merges; a failing batch is bisected to find the change that broke it. This is standard industry practice. *(sensor)*
- Waiting for the project's CI checks is a gate, not an agent that polls. Checks identified as flaky are retried a limited number of times. *(sensor)*
- A project can require human approval as a gate for all pull requests or by rule (e.g. changed paths, size, or a risk classification made by the review step). *(sensor)*

### 1h. Internal Defects and Enhancements

Internal issues come from operators, from agents (work discovered during a step), from alarms, from Self-Improvement (2a) and from the CI and deployment adapters. The source is trusted, so this process has fewer gates than the external ones.

- **Input queue:** Internal issues. Goal: keep this queue empty.
- **Step:** Separate defects from enhancements.
- **Step:** Identify duplicates, as in 1b.

For defects:

- **Step (sensor):** Reproduce the defect, as in 1c. A defect that cannot be reproduced goes to the Unreproducible defects queue (1d).
- **Step (guide):** Classify the defect, as in 1c.

For enhancements:

- **Step (guide):** Understand the problem behind the request. Questions go to the filing operator through Ask a Human.
- **Step:** Verify that the change serves the project goals. This step can request a human review.
- **Step (guide):** Design the solution.
- **Step (guide):** Classify, prioritize, estimate.

For both:

- **Step (guide):** Create an implementation plan and generate tasks, as in 1c.
- **Output queue:** Ready for implementation.
- **Output queue:** Unreproducible defects.

Differences from the external processes:

- There is no sanitization, rate limit or quarantine. An internal issue that derives from untrusted content, e.g. a log file attached by an adapter or a defect discovered while working on an external issue, inherits the untrusted label (see Security).
- Interview loops are Ask a Human requests with the deadlines defined in Common Activities. In 1d, the interview is skipped when an agent, an alarm or an adapter filed the issue, and a defect that becomes reproducible returns to this process.
- An issue filed by an agent links to the work item and the step run it was discovered from.
- Status changes are reported to the filer: the operator's inbox or the originating work item.
- A request that does not serve the project goals is closed with a reason.
- The number of issues that agents file per period is limited, so that the factory cannot flood itself with work.

### 1i. Keep The Lights On (KTLO)

This process runs on a schedule or is triggered by events such as a CVE. Its tasks have normal or low priority unless stated otherwise. It checks for:

- New releases of tools in the tool chain. Testing them can require a parallel tool chain.
- New releases of components in the Bill of Materials (BOM). These can require dedicated integration testing.
- CVEs that require configuration changes in the tool chain or BOM. These have very high priority.
- Changes in API contracts of producers or consumers we integrate with. These can require dedicated integration testing.

The process:

- **Scheduled step (sensor):** Scan for the changes listed above: compare the tool chain and the BOM against available releases, match the BOM against vulnerability databases, and compare API contract definitions. Populate the KTLO queue. This is a computational step.
- **Event trigger:** A newly published CVE that matches the BOM populates the KTLO queue at once, as a `ktlo` item labelled `sofa:cve`.
- **Input queue:** KTLO. The class is a valid input on its own: an operator, an agent or an adapter can file a `ktlo` item directly for one of the findings above, and the item then carries the label of its cause. The queue records where work waits, not where it came from.
- **Step (guide):** Assess each finding: read release notes and changelogs, identify breaking changes, classify the risk and state the testing it requires (parallel tool chain, dedicated integration testing). Release notes are internet content and carry the untrusted label (see Security). For BOM components, apply the dependency review from Security.
- **Step (guide):** Group updates by rule, generate issues and tasks, classify, prioritize, estimate.
- **Output queue:** Ready for implementation.

Implementation and validation follow 1f and 1g.

Requirements:

- A machine-readable BOM is generated and kept current for each project. Vulnerability databases are matched against it continuously, not only when an update is considered.
- Updates are proposed as tasks that are grouped by rule (e.g. all minor updates of one ecosystem together), created on a configurable schedule, and limited in how many are open at once.
- Updates below a configurable risk level (e.g. patch updates with passing tests) can merge without further review.
- Vulnerability fixes bypass the schedule and the limits. Cooldown periods can be configured to avoid integrating compromised components.
- A view per project lists pending, blocked and ignored updates.
- Changes in API contracts are detected by comparing the contract definitions of two versions for breaking changes. Hyrum's Law says this is not enough; integration testing is still required.

### 1j. Refactoring

Today, AI-written code is not good enough to keep a large code base in good quality over years. To counter the slop that accumulates from many individually decent changes, we need a constant stream of architecture, design and code reviews of components. These reviews work at a higher level of abstraction than code reviews of a single change or component. That is intentional, because the interaction between components is a source of complexity of its own. The higher level requires a lot of context. Open: a multi-stage approach in which one model scans the code for opportunities and a second model removes false positives.

- Prioritize by importance of components, by density of defects or by density of changes.
- Reduce dependencies between components and layers. Fix dependency direction violations. Reduce coupling. Increase modularity.
- Verify responsibilities of classes, components and layers. SOLID.
- Verify API quality (minimal exposure to Hyrum's Law, easy to use correctly and hard to use incorrectly, easy to use versus easy to implement, ...).
- Remove duplicated code (DRY). Current models love to repeat code, but are not good at keeping the copies consistent over time.
- Verify coverage of unit tests. Remove redundant tests. Current models love to write too many tests that are too similar. ([test smells study](https://arxiv.org/abs/2410.10628)).
- Verify that APIs use contract verification. Check input expectations and invariants.
- Keep documentation in sync with implementation.
- This list is not complete.

The process:

- **Scheduled step (sensor):** Gather statistics daily/weekly/monthly/yearly over code changes and defects. Populate the Refactoring queue.
- **Scheduled step (sensor):** Monitor external triggers. Populate the Refactoring queue.
- **Scheduled step (sensor):** Monitor the tool chain, the BOM and the API contracts of producers and consumers we integrate with. A detected change populates the KTLO queue as a `ktlo` item labelled with its cause (see §1i).
- **Input queue:** Refactoring, and KTLO items that require work in the code base. A `ktlo` item is processed like a refactoring item — indirect-value classification, definition of done, task plan, implementation, review — and keeps its own work class and cause label so audits can tell the two apart.
- **Step (guide):** Generate issues and tasks, classify, prioritize, estimate. This requires a different skill than classifying defects or enhancements, because refactoring and KTLO usually have no direct customer value.
- **Output queue:** Ready for implementation.

Improvement observations and value gating:

- Nit-picks and improvement ideas discovered during work are stored as structured observations in the memory of the cited source file, not as tracker chores. A scheduled review step (monthly by default, quarterly optional) scans these observations, removes stale/already-fixed entries, and promotes only coherent groups whose benefit clears the system's measured resolution overhead.
- Classification can reject work as not worth the estimated effort against that measured overhead (which adapts automatically as the system's own runs/requests/cost change). Rejected items park in `low-value-candidates`; a scheduled review groups related candidates into one complete work order when the aggregate value clears the bar. This is not a concurrency or WIP cap; capacity remains a business decision through model request limits.
- Unrelated findings discovered during research are filed as separate issues (or memory observations) rather than subtasks of the current work order; a task is one complete work order without a todo list of tracker subtasks.

Requirements:

- The statistics step uses existing analysis tools where they exist (duplication, dependency rules, complexity, test coverage, mutation testing, hotspots of change and defects). Models judge and prioritize the findings. *(sensors)*
- Architecture rules (allowed dependency directions, layer boundaries) are stored in a machine-checkable form and enforced on every pull request. The error message tells an agent how to fix the violation. *(sensor)*
- Each component has a quality grade (smelliness) that is tracked over time. *(sensor)*
- Refactoring and KTLO receive a configurable share of the project budget, so that they are not permanently outranked by work with direct customer value. The Coordinator can request budget changes based on failure rates or missed-defect rates.

## 2. Self-Improvement

All tasks are stored in a database for reporting and analysis.

All agents provide a retrospective of their task. Other models can review the task and provide a different retrospective. Any change that produces the same output with cheaper models or fewer tokens is a good change.

- Every step run records a trace: prompts, model responses, tool calls, token counts, cost, duration and outcome. The trace is linked to the step, task, issue, project, skill version and model.
- Skills are versioned. Every step run records the skill version it used, and a skill can be rolled back to an earlier version.
- A step run can carry scores from several sources: computational checks, model judges and humans.
- Outcomes that become known after the merge (reverted, caused a defect, needed rework) are attributed back to the step runs that produced the change. *(sensor)*
- "Same output" is judged by quality measures. A change that lowers cost counts as an improvement only if those measures do not get worse.

### 2a. Scan for Inefficiencies

- **Step (sensor):** Scan retrospectives and identify opportunities for self-improvement that reduce cost or work.
- **Step (sensor):** Scan stored tasks and generate retrospectives from an observer's perspective. Differences between the agent's own retrospective and the observer's retrospective can be improvement opportunities, or can change which models are usable for a step.
- **Step:** Generate issues to improve tooling.
- **Step:** Generate issues to improve skills.
- **Step:** Generate issues to improve model routing.
- **Step (sensor):** Compare actual cost against estimates. Improve the estimation process.
- **Step:** Create experiments for model or skill changes.
- **Output queue:** internal-enhancements. Here changes are reviewed against project goals and can get a human review.

This creates issues for Sofa itself. Sofa is therefore its own customer and needs its own budget.

### 2b. A/B Experiments to Find the Best Model for a Task

A simple randomized controlled experiment compares two models or model variations on a task. We measure token use, context size, wall-clock time, dollar cost, human interactions, message board interactions, Coordinator interventions, tool usage, failure rate, all quality sensors of code reviews, etc. We either want better quality at the same price or a reduced price at the same quality or better quality at reduced price. 
Cost is a deterministic signal easy to measure precisely, but cost distribution over tasks is heavy-tailed.
Quality is a composite of many sensors of which some might improve and others might deteriorate. 
The controller or the operator can make a judgment call at the end of the experiment. Since experiments are kept in the dashboard, reverting a decision is trivial.

- An experiment states in advance: the hypothesis, the primary measure, the quality measures that must not get worse, the assignment ratio, the minimum sample size and the conditions for stopping early. Success cannot be declared early; the experiment is incomplete and inconclusive until it reaches the minimum sample size. This is standard industry practice.
- Assignment is random and is recorded on every step run. An experiment can be stopped and its change rolled back at once.
- Stored step runs can be collected into benchmark sets and replayed offline against another model or skill version before a live experiment starts.
- The required sample size is calculated by the system.

### 2c. A/B Experiments for Skill Changes

Test two different definitions of a skill for a task. The method is the same as for model testing.

### 2d. Measure Our Own Overhead

An A/B experiment with and without retrospectives, plus an account of all work done for self-improvement, tells us the token and dollar cost of our overhead.

## 3. Reporting and Dashboard

The graphs on the dashboard are configurable; every project knows best which metrics are worth watching. Graphs can show goal lines and raise alarms. For the range of configuration options, see Excel: we need at least bar, line and scatter graphs, stacked or absolute. Long-term graphs show configurable events. Dashboards are per project. Open: dashboards at team or global level.

- Events on graphs include model changes, skill version changes, and the start and end of experiments.
- Every graph can be filtered by process, step, skill, model and time range. From a graph, the operator can drill down to the issues, tasks and step runs behind it.
- Alarms have a severity, are sent to configurable channels (Workbench, chat, e-mail) and can be silenced. An alarm automatically opens an issue.
- We remember consumption of budgets per task step.
  - An issue costs the sum of the cost of all tasks for that issue, successful or failed.
  - A task costs the sum of all steps executed for it, successful or failed.
  - Waste is the cost of all failed task steps.
  - Since we pay per subscription, cost is distributed over all steps that used that subscription proportional to usage (tokens). Unused tokens are a different form of waste not attributed to tasks. For the current time period, cost is an estimate based on full usage.

### 3a. Input Queue Status

- Graph of count per Priority
- Graph of estimated cost per Priority
- Age of waiting issues/tasks
- Blocked work: items waiting for a dependency, a gate or a human, with their waiting time

### 3b. Work in Progress, Throughput

- Budget use
- Success rate of code reviews
- Running agents per project, queue and model, with concurrency limits, retries in progress and rate-limit status
- Budget forecast: rate of spending against the budget remaining in the period. "How much month is left at the end of the budget?"
- The bottleneck in the process (Theory of Constraints: there is always exactly one bottleneck)

### 3c. Inspector

- Look at any currently running agent to see what it is doing. Enter steering guidance.
- Inspect past steps.
- Trigger observer retrospectives, leave a human retrospective.
- Pause, stop or restart a running agent.

### 3d. Completed Work

- Graph of tasks/issues per Priority per hour/day/week/month
- Waste reporting: rework and failed tasks are accounted for at issue level
- Graph of dollars per Issue/Workflow/Task
- Graph of age of issue per hour/day/week/month
- Bad changes: reverts
- Unit test coverage
- Time from intake to merge per issue, and the share of merged changes that later needed a fix

### 3e. Experiments

- Running and completed experiments with their measures, sample size and result

## 4. Workbench

### 4a. Inbox

The Inbox holds the tasks that require operator input.
- Each operator has one inbox with all open questions and approvals across projects, ordered by priority and by how much work each one blocks.
- Each request shows the situation, the choices and their consequences, links to the work item, and can be answered with one action.
- Requests have an owner, a deadline, reminders and escalation to another operator.
- Every answer is recorded on the work item together with who gave it and when.
- The Workbench can be reached through more than one channel (web, chat). Channels are added through adapters.
- Operator input is either the selection of an option in a multiple-choice question, or a conversation in which the operator asks for clarification and gives free-form answers to questions.

### 4b. Explain to me

Interface for a human to explore the system in a conversation with a model. This is a place to research current architecture, get a visualization of dependencies, a sequence diagram of a feature, find out why the toolchain did or didn't do something, watch a video summarizing recent changes to the system, diagnose a production problem, etc. 

## 5. Coordinator

- The entire system can run in the background. The Coordinator detects crashed or stalled agents and restarts them, or triggers a message board review.
- It optimizes the use of token budgets across model providers.
- It routes tasks to the most efficient model.
- Steps operate within a given budget. If an agent cannot complete a step within its budget, the Coordinator triggers a message board or human review, or reruns the step with a better model.
- It manages the internal message board.
- Open: multiple Coordinators for scalability.
- The Coordinator interacts only with agents, not with tools. It can run outside the sandbox.

Scheduling:

- The Coordinator picks the next work by priority among the items without open blockers.
- Concurrency limits apply per project, per queue, per model provider and per shared resource (git host, CI and build servers, host CPU load, etc.).
- The number of agents for a queue scales with the waiting work between a configured minimum and maximum.
- Processes can be triggered by a fixed interval, a calendar schedule, a condition check, an event, or manually. Because events can arrive more than once, triggered actions must be safe to repeat. We have both push and pull events, e.g. a pull event could be an empty implementation ready queue and trigger more external defect reviews, a push event could be too many rework tasks trigger a pause of all processes that create more implementation ready tasks.
- An operator can pause all work of a project or of the whole installation at once.
- The coordinator can adapt to bottlenecks, e.g. too much work in progress triggers reduction of new issues/tasks being picked up. Too many unreviewed changes triggers a shift of budget from development to review. CI overload because too many mergesets break the build and bisection is too expensive triggers increased quality bar for code reviews.

Reliability:

- An agent that reports no activity within a configurable time is treated as stalled. Every step has a maximum run time.
- Agents misbehave when their context gets too full. The thresholds depend on the model and even on the model variation. The Coordinator can force compaction or a hand-over to a new agent.
- The Coordinator chooses how to respond to a failed step: rerun it with a better model (the agent made no progress towards the goal), rerun it with a higher budget (the agent was almost done, but the estimated effort was wrong), or trigger a human review (the agent did something else).
- If a step has to be restarted, the previous run counts as waste. If the rerun picks up where the previous run was interrupted, it does not.
- Failed steps are retried with increasing delays up to a maximum number of attempts. Work that exceeds the maximum goes to a failed-work queue for review.
- If the state of a work item changes while an agent works on it (closed, cancelled, blocked, reprioritized), the agent is stopped.
- Coordinator state is durable. After a Coordinator restart, running agents are adopted and not started again, and no work is lost or done twice.
- After a runner, Coordinator or host interruption, recover to a consistent state from durable records. Work items, dependencies, workspaces, decisions, completed checks and spending must agree before dispatch resumes. Preserve usable progress, rerun only work whose result cannot be established, and account for interrupted attempts. If the result cannot safely be determined, park the affected item with the evidence instead of reporting success or repeating a completed action. The database and recovery algorithm are implementation choices.

Operating limits and operator recovery:

- The operator sets finite limits for concurrency, CPU, memory, working storage and step duration. Reserve enough capacity for the runner and its database. Stop admitting work at a limit, expose the limiting resource, and resume only when it is safe. If authoritative state or budget metering is unavailable, do not start chargeable work or mark work complete.
- Bound storage for worktrees, build artifacts, logs, traces and backups. Remove disposable data from closed work first. Retain the state, evidence and work needed to resume open, gated and rework items; if safe cleanup is insufficient, pause and notify rather than deleting it. Keep outcome and cost summaries after detailed traces expire.
- The operator must be able to see the last progress, limiting resource, blocked items and reason for a pause; pause, inspect, repair, and resume without resetting budgets. A health check outside the runner reports when the runner itself cannot report. Provider outages use bounded backoff or an eligible fallback; expired credentials require operator attention, not unlimited retries.
- Configure a backup interval, retention and restore target for work records, ledger, configuration versions and non-reconstructible workspace changes. Keep a recoverable copy outside the failed instance. Exercise restore before the unattended run; verify the recovered state against the known backup point and identify later work needing reconciliation before resuming.
- An interrupted sofa init is not resumable: when it created .sofa/ledger.db and stopped before the operator binding was written, the next run refuses with "ledger exists but operator binding is missing"; to recover, delete .sofa/ledger.db and rerun sofa init.

Budgets and models:

- Budgets exist at the levels of installation, team, project, class of work, issue and step, and also per model and per provider. Each has a reset period, a soft limit that raises an alarm and a hard limit that stops work.
- A step can be limited by the number of agent iterations as well as by money.
- Request and token rate limits per provider and model are respected. On a provider error or rate limit, the Coordinator falls back to another configured model.
- Models are reached through one provider-independent interface, so that a model can be exchanged by configuration. Both metered API access and flat-rate subscriptions are supported, and the usage of both is recorded.
- When a model or model version changes, the skills and process definitions that use it are checked again against the benchmark sets before the new model does live work.
- Relevant budgets: 
  - CPU on service hosts limits how many agents can run in parallel
  - Rate limits per service provider determine the max number of parallel agents using a model from that provider
  - Rate limits per model determine the max number of parallel agents using that model
  - Token budgets per model and per service provider per time determine how many steps can be executed with that model/provider per time.

Key Decisions:
a) Triage
  - Pick the open task with the highest customer impact that fits into the leftover budget for its step.
  - Prefer finishing open issues over starting new work.
  - Prefer high-priority defects over enhancements. Low-priority defects can starve.
  - If we have budget pressure: pause scheduled processes like incoming defect reviews.
  - Report idle when the backlog is finished; identify blockers when work remains and alarm on a stall or a missed deadline.
  - Trigger an alarm if budget is zero
b) Pick the right model for the task
  - Each task is classified for its complexity. Maybe the estimated effort is sufficient for that, but there might be low-complexity tasks that just require a lot of work, and we might need an additional complexity attribute. Each step has a preferred model variant per complexity, e.g. for implementation task of low complexity use Opus 4.8 High, for implementation task of high complexity use Fable 6.2 Medium. These are initially a preference in configuration and are updated by experiments. If multiple models can handle the task step, pick the lowest cost in $, if there is still no winner, pick lowest wall clock time.

## 6. Security

- Because models write prompts for other models, we must protect against malicious input, hallucinations and models that misunderstand instructions, intentionally or accidentally. Agents run in a sandbox. Steps that move information out of the sandbox (e.g. merging a pull request into the production code base, or interview loops) are gated and protected.
- The tools that agents have access to are restricted to the sandbox as well. Agents can run shell commands and write their own scripts, so their entire environment is part of the sandbox.
- Tools can require authentication, e.g. SQL access to a database or interaction with GitHub. API keys, SSH keys and other credentials are handled safely.
- A coordinator monitors tool use and flags violations for a human. Once a violation is detected, the tainted issues and tasks are quarantined. Because this monitoring runs inside the sandbox, it needs a special coordinator, which is protected from manipulation.
- Some tasks need access to the internet, e.g. to populate input queues or to research the state of the art for design tasks. Their results can also be tainted by prompt injections.
- Sandboxes are created per task and discarded afterwards. Network access is denied by default and opened per step through an allow-list.
- Credentials are never placed in an agent's environment or prompt. A broker outside the sandbox holds the secret and performs the authenticated call on behalf of the tool.
- Content from untrusted sources (reporters, the internet) is labeled, and the label is inherited by everything derived from it. Gated steps check the label.
- Steps that process untrusted content run with a reduced set of tools: no credentials and no ability to write outside the sandbox.
- Configuration stored in a project repository is treated as untrusted input. It cannot define commands, credential sources or tool endpoints; those come only from configuration that operators control.
- Output is scanned for secrets before it leaves the sandbox (commit, comment, message).
- Dependencies that an agent wants to add are checked before installation: the package exists, is not brand new, has no known vulnerabilities, has an acceptable license, is an active project with developer support, and so on, up to and including a human review by the company's legal team. A skill for the reviewer holds the details. The review also runs on updates of a dependency, because its situation or license can have changed.
- Gated actions, approvals, configuration changes and security violations are recorded in an audit log that agents cannot modify.
- Research steps run untrusted repository test code inside the existing bwrap sandbox (unshare-all, no network, cap-drop ALL, prlimit).
- Research steps bind TMPDIR read-write per attempt and grant the venv interpreter read-only.
- bwrap 0.12.0 sets no tmpfs size cap, which is an accepted risk.

## 7. Project Memory

The project memory contains:

- Architecture overview
- Component overview
- Project-specific guidelines and rules
- Process overview

It is not intended for human consumption. If a human wants to read it, a model generates a human-readable representation.

The project memory is a repository that lets agents navigate quickly to relevant information instead of scanning the code base. It includes a knowledge graph of information that agents found unintuitive or unexpected.

- A short entry document serves as a table of contents that points to the detailed documents. Agents load details on demand instead of loading everything.
- An agent can add a memory entry during any step. Relevant entries are provided to an agent at the start of a step.
- The memory is versioned together with the code base and changed through the same review process. Each entry records its source (task, step run) and date.
- A scheduled step checks the memory against the code and corrects or removes entries that are out of date. It can also consolidate entries or rephrase them to reduce their context impact. File-scoped improvement observations are memory entries consumed by that scheduled review: it removes stale entries and promotes or ignores them, so observation locations need not be kept current between runs.
- Old closed work items are summarized, so that history stays searchable without filling an agent's context.

The five rules below decide what becomes a memory entry or a decision record, and how it is written, read and kept current: the admission test, the decision-record trigger, the writer, the reader and the staleness rules. Each rule is a promise a reviewer can check against a diff.

- **Admission test.** A fact enters the memory only when both hold: a fresh agent would have to re-derive the fact from the code, and that re-derivation costs more than reading the note. A fact a fresh agent re-derives faster than it reads the note stays in the code.
- **Decision-record trigger.** A decision earns a record when it is easy to re-litigate, when it constrained an interface, or when it corrects an earlier decision. The record is a row in the `design-decisions` note and the argument behind it lives in `docs/design`; there is no separate record directory and no second file to keep in sync.
- **Writer.** The agent that found the fact writes the entry, in the step that found it, committed with the code it describes and reviewed like code.
- **Reader.** Agents read the memory directly; humans read the generated human-readable representation. The memory itself is not written for humans.
- **Staleness.** Each entry records its source, its date and when it expires. Expired entries are filtered on read. A wrong entry is corrected by a new entry that `supersedes` it rather than by rewriting history in place, and a task that changes the fact updates the note in the same change.

## 8. Interfaces

- Integration adapter for issue tracking to populate external defect and enhancement queue.
- Integration adapter for messaging for alarms and status updates.
- Integration adapter for CI failures. It represents a sensor for bad merges.
- Integration adapter for Deployment failures. It represents a sensor for bad merges.
- Integration adapter for team communication, e.g. Slack.

## Appendix A. Candidate Components

The requirements above do not name tools. This table lists open source components that could implement each area, and the features that requirements in this document were derived from. The features of Beads, Gas City, Symphony and LiteLLM were read from their documentation in November 2026; the others were checked for open source status and license in November 2026, with results noted in the table.

| Area | Candidate components | Features the requirements draw on |
| --- | --- | --- |
| Work items, dependencies, gates, process definitions | Beads | Ready-work query sorted by priority, atomic claim, dependency and link types, audit trail, metadata, process templates with variables, conditions and cross-cutting steps, gates (human, timer, CI run, pull request), agent memory, summarizing of old items. Read its code before adopting: public criticism of Beads' code quality exists; if it resists, the store is replaceable with plain SQLite and a schema |
| Orchestration | Bespoke thin process runner (see Appendix B); Temporal as a general-purpose alternative; Gas City as a pattern reference only | Triggers (interval, schedule, condition, event, manual), agent pools scaled between a minimum and maximum, health checks, adoption of running agents after a restart, layered and importable configuration; durable timers, retries and waits for humans. The runner drives Beads through `bd serve` (one loopback HTTP work surface with an OpenAPI document at /v0, claims arbitrated in the SQL server) instead of forking `bd` per call; note that hooks and the per-command auto-commit do not run under `bd serve` Gas City is read for patterns, not adopted as a foundation: Yegge's August 2026 retrospective says the harness fell apart with a model upgrade. Temporal verified: server and SDKs MIT licensed |
| Tracker integration and agent runs | OpenAI Symphony (reference specification) | Tracker adapter with a normalized issue format, one workspace per issue with lifecycle hooks, bounded concurrency, stopping runs when the issue state changes, retries with backoff, workflow file kept in the repository, secrets kept on the host |
| Agents | OpenHands, OpenCode, Goose, Codex CLI and others | Headless runs; control through the Agent Client Protocol. Claude Code can be used through the user's own subscription but is proprietary, not an open source component |
| Model gateway | LiteLLM, Portkey | Budgets per installation, team and key with a reset period; request and token rate limits; caps on iterations and dollars per agent session; fallbacks. Verified November 2026: LiteLLM is open source; Portkey's production gateway is MIT licensed. LiteLLM serves both metered APIs and a GitHub Copilot provider (`copilot/…` via Copilot auth), and OpenAI-compatible local endpoints (custom base URL), so metered and flat-rate subscriptions are reachable through one gateway; dollar attribution for flat-rate subscriptions needs a configured rate table. Budget caveats that matter here: budgets are enforced against spend read from a database, so they need Postgres and fail open when the proxy runs without one; the reset time is readable (`budget_reset_at` on `/key/info`, hours-to-reset as a Prometheus gauge), which is what an automatic unpause reads; a window opens with the first request that finished on a model, so a period is not a calendar month; the gateway reserves an estimated cost per request, so the estimate must be declared from observed output; and models priced at zero skip budget checks, which is why the local flat-rate provider cannot be capped by the gateway |
| Traces, scores, experiments | Langfuse; promptfoo and Inspect AI for offline replay | Traces with cost, prompt versions, scores from several sources, benchmark datasets. Verified November 2026: Langfuse self-hosted runs on the FOSS edition; enterprise features are a separate non-FOSS code base, keep to the FOSS features |
| Dashboards and alarms | Grafana | Thresholds as goal lines, alert rules and channels, event annotations, filter variables |
| Content scanning | LLM Guard, NeMo Guardrails; Prompt Guard 2 (open model weights with a gated download, a classifier not a scanner tool); gitleaks (MIT) | Scanners for injection, hidden text, secrets and personal data; gitleaks covers the output secret scan before content leaves the sandbox. Detection is best-effort; the label and isolation mechanism in Security is the primary control |
| KTLO | Renovate (verified November 2026: AGPL-3.0-only, maintained by Mend), OSV-Scanner, Trivy, Syft, Dependency-Track; oasdiff, buf CLI | Grouping rules, schedules, limits on open updates, automatic merge by rule, vulnerability alerts that bypass the schedule, update overview, BOM generation, breaking-change detection. Pact removed from this row: it is AWS's LLM-agent behavior verification framework, not an API contract tool; contract assertions per 1i use consumer-driven contract test libraries (e.g. Hypothesis, fast-check, JEPSEN) |
| Refactoring analysis | SonarQube Community Edition, Semgrep (OSS core; Pro features are separate), jscpd, dependency-cruiser, ArchUnit, Stryker, PIT | Duplication, rule checks, dependency rules, quality ratings, mutation testing. Verified November 2026: SonarQube's taint rules and some ratings features are not in the Community Edition, check before relying on it for the component quality grade |
| Sandboxing | Containers, dev containers, E2B, Kubernetes | Disposable environments, network policy. Daytona dropped from the open source list: its final public release is AGPL-3.0 and effectively hosted-only. Note: container isolation has no equivalent primitive on Windows, the cross-platform assumption needs a per-platform isolation strategy |
| Merge queue | Build (rebase onto current target, re-verify, bisect failing batch) on top of Beads' own exclusive-access primitive `bd merge-slot` (one holder, status open/in_progress, `metadata.holder`, priority-ordered `metadata.waiters`); bors-ng as archived reference | Standard industry practice; the serialization primitive exists in the tracker, the rebase and bisect logic does not — verified November 2026 |
| Project memory | No component needed: requirement 7 already defines it as a repository versioned with the code; navigation via ripgrep or BM25 full-text search | Table of contents plus on-demand loading, knowledge graph entries, source and date per entry |
| Workbench inbox and chat adapters | Build (single web page, one action per request, over the work-item gate records); messaging adapters per Interfaces for chat and e-mail | Situation, choices and consequences presentation, deadlines, escalation, recorded answers |
| Published practices (not components) | Stripe Minions, OpenAI harness engineering, StrongDM Software Factory, Gas Town, Anthropic harness design | Computational steps mixed with inferential steps, a limit on CI rounds, isolated environments; repository as the system of record, documentation upkeep by agents, lint messages that explain the fix, quality grades; tests the implementer cannot change; merge queue; re-testing when the model changes |

## Appendix B. Minimum implementation to experiment

The experiment runs one installation against [Chufu](https://codeberg.org/hscheidler/Chufu) (local checkout:
[`../b-tree`](../b-tree)) on Linux, in a Docker container with b-tree-devtools mounted. Its only imported
input is Chufu's own `TODO.md`; no external tracker, sanitizer or agent sandbox is required for this
trusted-input experiment. This is not a decision about which third-party scanners or sandboxes to use
for external inputs (§6).

See the [implementation plan and milestone tests](Appendix%20B%20Implementation%20Plan.md) for delivery order, devcontainer checks and acceptance drills.

### Milestone 1: run Chufu's backlog

- Import each actionable TODO entry, including its context, into Beads as an **unclassified internal issue**. Retrying an import of the same entries must not create duplicates. Skip only external-input processing: classify the kind, check for duplicates, reproduce defects, classify impact (indirect value for refactoring), risk, cost and priority, define done, then create tasks with dependency links for triage. No imported entry goes straight to implementation. There is no need for a scheduled refactoring producer.
- The process runner and Coordinator manage Git worktrees, scheduling and a durable budget ledger. Use Beads for work records and project memory (`bd remember`); SQLite is the fallback if Beads is unsuitable. Use OpenCode headless, LiteLLM for Copilot and local Strata, and self-hosted Langfuse for traces. Record hand-overs and retrospectives. Run definition of done and verification under models different from the implementer, including on fallback.
- One shared Chufu budget covers defects, enhancements, imported refactoring, diagnostics, review and rework. No class reservation or Sofa-self budget in this milestone. Strata handles one request at a time and shares CPU and memory with the runner; meter its tokens and iterations locally. The operator supplies spending limits and the six Copilot variants (two per price tier) with rates before activation.
- Protect tests, implement, run checks, verify each criterion, then review. Correct candidate pre-review failures in the same workspace; a failed review or merge check sends the **same task** to urgent rework. Every candidate correction uses one of the task's risk-based allowance; at exhaustion the referee decides, and a referee park or exhausted referee rounds open a human gate with operator direction rather than parking silently in `failed-work`. Provider/gateway/timeout/output-contract failures never use that allowance, and guard/test-only repair has no fixed budget: it stays with `protect-tests`, preserves the worktree/branch, never parks in `failed-work`, and opens a human gate when failure states stop progressing. Agent iterations within a step are a separate cost-band limit.
- Route a release-time risk approval through the independent referee first; only a referee park for a genuine product/scope choice or unavailable permission becomes a manual Beads gate. Record any required operator decision as a manual Beads gate with its question, owner, deadline and answer; release the worker slot while waiting. A timeout parks the item and never grants approval. The operator can answer in Beads; other eligible work continues without an inbox or an expert agent.
- **Successful merge (experiment metric): Chufu builds and all unit tests pass on the candidate revision.** Record revision, commands and results. A failed, missing or partial run is not success. No Codeberg PR, push, hosted CI, batch bisection or deployment is required to count it. Earlier review and approval gates are still prerequisites. The exact local checks are in the [M1 profile](Project%20Configuration/process.mvp.yaml).

### Milestone 2: improve the factory while it works

Add the agent message board (Ask the Expert) and the human inbox (agent-triggered questions and approvals, reminders and escalation). The inbox acts on the same durable decisions operators could answer in Beads in M1. Activating M2 must not discard waiting decisions, interrupt unrelated Chufu work, reset budgets or change the process version of work already in progress.

### Acceptance and evidence

- Preview a mixed import; import it twice. Demonstrate classification and deduplication, a defect reproduction and an unreproducible outcome, an enhancement, an imported refactor, task dependencies, a failed review followed by rework, and a human gate while another task progresses.
- Interrupt the runner and Coordinator separately, including after a check completes but before its outcome is reported. Recover live agents or resume from recorded progress. Verify consistent work and spending, no duplicate tasks or counted merges, no budget reset, and visible accounting for work that had to be repeated. Exercise a resource pause, restore, and operator resume (§5).
- Run for at least a week or until the offered work is exhausted; report the actual duration, successful merges, parked/blocked work, waste, peak work in progress, and spend against limits. An early finish is backlog completion, not a week of uptime.
- **Sustained quality is a hypothesis, not a pass condition established by green tests.** Record the starting revision and compare review failures, rework, later defects/reverts and their observation windows with the cost and throughput of the run. Report negative or inconclusive results, including too few changes or too little follow-up. Neither a green build nor a short soak establishes indefinite quality.
