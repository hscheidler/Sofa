# Guidelines for reviewing an existing system

These guidelines are for **bounded, comprehensive reviews**, not reviews of a proposed diff. A review might cover an API and its consumers, a component, a protocol, a user journey, or a build pipeline.

The aim is to answer: **Does this part of the system meet its actual responsibilities under realistic use, change, and failure?** A checklist guides the investigation; it is not itself evidence that the system is sound.

## 1. Set up the review

### Define the unit and its boundaries

Record:

- **Purpose:** What outcomes does this part of the system exist to provide?
- **Scope:** Which code, configuration, data, deployments, and versions are included?
- **Neighbors:** Who calls it, what does it call, and where does data cross trust or ownership boundaries?
- **Stakeholders:** Users, API consumers, maintainers, operators, and security or compliance owners.
- **Constraints:** Compatibility commitments, latency targets, resource limits, deployment environments, and other requirements.
- **Exclusions and unknowns:** For example, external API consumers may not be visible in the repository.

Select representative scenarios: common use, important edge cases, expected changes, misuse, and failures. Give important quality requirements measurable responses where possible:

> Under peak expected load, if the payment provider times out after accepting a request, a retry must not create a second charge. The user must be able to determine the eventual outcome.

This is inspired by the SEI’s architecture evaluation approach, which uses prioritized scenarios to identify risks and tradeoffs rather than treating qualities such as “reliable” as self-explanatory. [1]

### Inspect from multiple directions

Use several complementary passes:

1. **Outside-in:** Start with user tasks and consumer code. What do people actually need?
2. **Inside-out:** Inspect implementation, state, invariants, dependencies, and failure handling.
3. **End-to-end:** Trace representative scenarios across boundaries, including recovery.
4. **Change-oriented:** Pick plausible changes and determine what must change together.
5. **Adversarial:** Consider misuse, malicious input, failures, overload, and partial completion.
6. **Evidence-oriented:** Compare intended behavior with tests, runtime configuration, operational data, and observed use.

Perspective-based reading has empirical support: in one industrial study involving 60 developers, teams using scenarios found more unique defects than teams using checklists. That is evidence for the technique in that setting, not a guarantee that it always wins. [2]

---

## 2. Cross-cutting questions

Apply these to every review unit; use the specialized checklists below where relevant.

### Purpose and behavior

- Does the implementation solve the **current** problem, including the important cases users actually encounter?
- Are requirements, assumptions, and guarantees explicit? Where do documentation, tests, and implementation disagree?
- Are edge cases—empty input, invalid state, duplicates, cancellation, limits, and partial failure—defined?
- Are errors distinguishable from valid empty or default results? Can callers take an appropriate action?
- Are important outcomes observable to the user or operator, not merely logged internally?

### Design and change

- Is each responsibility located where its knowledge and decisions belong?
- Are volatile decisions isolated, or do callers depend on representation, ordering, implementation-specific errors, or incidental behavior?
- For a likely change, how many components must be modified in coordination? Which consumers break?
- Is complexity justified by a demonstrated need? Conversely, has a useful distinction been erased merely to simplify implementation?
- Are there multiple mechanisms for the same policy that can drift apart?

Information hiding is not simply “make fields private”: the useful question is whether a design decision can change without forcing unrelated modules to change. [3]

### State, concurrency, and resources

- Who owns each resource, and who creates, closes, releases, or expires it?
- Are lifetimes, mutation, sharing, and thread-safety rules clear and enforced?
- Can concurrent operations violate invariants, observe partially updated state, or race with cleanup?
- Are time, memory, queue growth, retries, and external resource usage bounded appropriately?
- What happens on cancellation, timeout, process termination, restart, or repeated execution?

### Security and privacy

- Identify assets, entry points, trust boundaries, and attacker-controlled inputs. Trace the relevant data flows.
- Is authorization applied at the operation **and data-object** level, including background jobs and alternate paths?
- Are validation and encoding appropriate to their contexts? Are safe libraries and bounded interfaces used?
- Are credentials, tokens, personal data, and internal details protected in responses, logs, traces, and error messages?
- Are defaults safe? Can a caller accidentally disable a critical protection?
- Do failures fail safely without silently granting access or losing the evidence needed to investigate?

Use a threat model to turn these into concrete abuse scenarios and validate mitigations; do not treat a checklist as a security certification. [4]

### Tests and operational evidence

- Which important behaviors are demonstrated by tests, and which are only assumed?
- Do tests exercise meaningful results and invariants, rather than only asserting calls to mocks?
- Are failure, boundary, concurrency, and recovery cases tested at an appropriate level?
- Can failures be diagnosed using existing logs, metrics, and traces without exposing sensitive data?
- Are assumptions supported by production observations where available? Where evidence is missing, record an **unknown**, not a pass.

Coverage is useful for finding unexecuted code, but it does not establish that assertions detect defects. Targeted mutation testing can expose weak assertions where the cost is justified. [5]

---

## 3. API review: provider **and** consumers

Review public and internal APIs, including language-level interfaces, libraries, services, events, and command-line interfaces.

### Usability and fitness

- Is the API **easy to use correctly and hard to misuse**? Are common tasks concise without making unusual but legitimate tasks impossible?
- Is it designed around consumer needs rather than the provider’s implementation convenience?
- Can a new consumer discover the right operation, understand its parameters, and predict its effects?
- Do names, types, return values, and errors use the consumer’s domain vocabulary consistently?
- Can callers accidentally swap same-typed arguments? Would distinct types, named parameters, or a parameter object make the distinction explicit?
- Are units, time zones, encoding, nullability, ownership, lifetimes, and mutation semantics unambiguous?
- Are legal call sequences and preconditions clear and, where practical, enforced by the interface?
- Are default choices safe and useful? Are exceptional or destructive behaviors explicit?
- Can consumers handle errors without parsing strings or knowing internal implementation details?

### Consumer evidence

Inspect a representative sample of real call sites, including the most important and the most unusual:

- Where do consumers write the same boilerplate, workarounds, conversions, or validation?
- Do they repeatedly combine operations, issue many small calls, fetch data they then discard, or depend on undocumented ordering?
- Are there unused features, misleading names, inconsistent usage, or repeated mistakes?
- Are consumer assumptions actually guaranteed by the provider? Include assumptions about performance, identity, side effects, and error behavior.
- Can a representative developer complete a realistic task using the API and documentation without coaching?

Try the task yourself, and when feasible observe someone unfamiliar with the API. Searching call sites alone reveals what existing consumers *did*, not necessarily what they struggled with or what inaccessible consumers need. API-usability research uses multiple evaluation methods, including task-based studies. [6]

### Contract and evolution

- Are guarantees appropriately specified without unnecessarily freezing internal choices?
- Are compatibility expectations defined for parameters, return values, errors, ordering, timing, and side effects?
- Are existing consumers tested against the provider where feasible? Can consumer-driven contract tests protect important expectations? [7]
- Are deprecation, migration, and version coexistence workable?
- For native or low-level APIs, are buffer capacity, lengths, integer ranges, ownership, and lifetime coupled or validated so callers cannot easily provide unsafe combinations?

Bloch’s API-design guidance is especially useful here: favor consumer-oriented design, avoid leaking implementation details, and make invalid use difficult. [8]

---

## 4. Component or class review

- **Responsibility:** Can its purpose and invariants be stated clearly? Does it have unrelated reasons to change?
- **Boundary:** Does its interface expose the right capabilities without requiring callers to understand internal state?
- **Dependencies:** Are dependencies necessary and directed appropriately? Are cycles, global state, or hidden service lookups creating coupling?
- **State:** Which states are valid? Can construction, mutation, exceptions, or concurrency leave an invalid state visible?
- **Lifecycle:** Are initialization and cleanup paired? Can the object be used before initialization or after disposal?
- **Consistency:** Are similar operations consistent in naming, errors, and behavior? Are domain rules duplicated elsewhere?
- **Substitution:** If an interface has multiple implementations, do all honor the same meaningful contract?
- **Change exercise:** Choose a plausible requirement change and trace all affected components, callers, tests, and configuration.

Do not infer a defect solely from a large class, dependency count, or architectural “smell.” Use those as leads, then demonstrate the maintenance or correctness consequence.

---

## 5. Protocol or distributed interaction review

Include both sides of the interaction, transport behavior, persisted state, and version skew.

- Define message meanings, allowed sequences, state transitions, and what each side may assume.
- Examine malformed, missing, duplicated, delayed, reordered, and oversized messages as applicable.
- What happens when a response is lost **after** the operation succeeded? Can retries duplicate side effects?
- Where retry safety matters, are request identifiers, deduplication scope, retention, and state updates designed consistently? What happens if an identifier is reused with different arguments?
- Are timeouts, retry limits, backoff, jitter, and cancellation coordinated so retries do not amplify overload?
- Are ordering, delivery, consistency, and durability guarantees stated precisely rather than implied by labels such as “exactly once”?
- Can old and new implementations communicate during rolling deployment? What happens with unknown fields or message versions?
- Are authentication, authorization, replay protection, confidentiality, and resource limits appropriate to the trust boundary?
- Can either side recover after a crash, partial write, or lost connection? Are stuck states detectable and repairable?

AWS’s discussion of idempotent APIs illustrates why a timeout is not proof that an operation did not happen, and why recording an idempotency key and applying the operation must be coordinated. [9]

---

## 6. Vertical-slice or user-journey review

Choose a concrete command and follow it from entry point to observable outcome: UI or client → authorization → business rules → persistence → external effects → response → background processing and recovery.

- Does every layer preserve the user’s intent, identity, and relevant context?
- Where are validation and authorization performed? Can alternate entry points bypass them?
- Are domain rules consistent across UI, API, jobs, imports, and administrative paths?
- What is the transaction boundary? What happens if the database update succeeds but an external action fails, or vice versa?
- Can repeated submissions, refreshes, retries, or concurrent actions produce duplicate or conflicting outcomes?
- Is the outcome understandable to the user, including pending, partial, failed, and recoverable states?
- Can an operator trace the journey across components and identify the point of failure?
- Do end-to-end tests cover a few critical outcomes, while lower-level tests cover detailed rules and failure combinations?

A study of 198 reported failures in five distributed data systems found that error-handling defects contributed to most catastrophic failures studied. That makes failure paths worth explicit review, though the study’s findings should not be assumed to generalize to every system. [10]

---

## 7. Build, toolchain, and delivery review

Trace the path from source change to deployed artifact, not just the build script.

- Can a clean environment build and test the intended version using documented commands?
- Are toolchains and dependencies identified and controlled? Are generated files and build inputs accounted for?
- Does the pipeline actually fail on relevant build, test, and security-check failures? Can important checks be bypassed unintentionally?
- Are developer, CI, and production configurations sufficiently aligned? Are environment-specific differences intentional?
- Are build credentials and permissions limited to what each step needs? Can untrusted code access publishing credentials or trusted caches?
- Can the deployed artifact be linked to its source, dependencies, and build process? Is provenance verified where required?
- Are artifact signing, integrity, repository access, dependency updates, and vulnerability response appropriate to the risk?
- Are deployment, migration, rollback or roll-forward, and recovery procedures tested? Can a rollback safely coexist with data-schema changes?
- Are builds and releases sufficiently repeatable and diagnosable for the project’s needs?

For supply-chain-specific detail, see OWASP’s guidance and the SLSA build requirements; adopt controls according to the actual threat model rather than claiming a security level from an isolated feature. [11, 12]

---

## 8. Operational readiness

For components that run in production:

- Are critical user-visible outcomes measured against agreed service objectives?
- Do alerts indicate actionable user impact or imminent risk, rather than merely reporting noisy symptoms?
- Are dependencies, capacity limits, overload behavior, and degradation modes understood?
- Can the service start, stop, deploy, and recover safely? Is state restoration or backup recovery tested?
- Do runbooks explain how to diagnose, mitigate, and escalate likely failures?
- Are logs and traces useful across service boundaries without leaking sensitive information?
- Are operational ownership and escalation paths clear?

Google’s production-readiness review is a useful example of adapting a checklist to a service and combining it with deep dives into request flows. [13]

---

## 9. Record findings so they can be acted on

For each finding, distinguish **confirmed behavior**, **risk**, and **unverified hypothesis**. Include:

1. **Scenario and expected behavior**
2. **Evidence:** Relevant code, consumer, configuration, test, trace, or reproduction
3. **Observed behavior and consequence**
4. **Scope and likelihood:** Which users, consumers, or environments are affected?
5. **Recommendation or next experiment**, including compatibility and tradeoffs
6. **Owner and disposition:** Fix, investigate, accept risk, or defer

Sofa writes these as the finding record in [Process Definition.md](Process%20Definition.md)
§2 (Finding records): **confirmed behavior / risk / unverified hypothesis** is the
`confidence` field (`confirmed-by-check`, `static-reasoning`, `hypothesis`); **scope
and likelihood** are `impact` and `likelihood`; **owner and disposition** are `owner`
and `disposition`; the recommendation is `fix`. Each finding also carries an `id` and
a `signature`, so a second perspective on the same code, and a later rework round,
are recognised as the same finding rather than new work.

Example:

> **Risk:** A client retries a create operation after a timeout, but the provider does not deduplicate requests.  
> **Evidence:** The client retries on timeout; the provider creates a new record for every request.  
> **Consequence:** If the first response is lost after creation, a retry can create a duplicate.  
> **Next step:** Reproduce the lost-response scenario; if confirmed, agree on an idempotency contract and add a regression test.

Conclude with **what was reviewed, what evidence was unavailable, residual risks, and the highest-priority actions**. “No findings” means only that none were found within the stated scope and evidence.

## Sources

### Research and foundational work

1. SEI, [Architecture Tradeoff Analysis Method](https://www.sei.cmu.edu/library/architecture-tradeoff-analysis-method-collection/) — scenario-based architecture evaluation and tradeoffs.
2. Laitenberger, El Emam, and Harbich, [Checklist and Perspective-Based Reading of Code Documents](https://publica.fraunhofer.de/entities/publication/1defe4b1-4e9d-47d6-a3f9-729013894a3b) — industrial quasi-experiment and replications.
3. Parnas, [On the Criteria To Be Used in Decomposing Systems into Modules](https://dl.acm.org/doi/10.1145/361598.361623) — information hiding and modular decomposition.
4. Microsoft, [Threat Modeling](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool) — data flows, boundaries, threats, and mitigation.
5. Petrović et al., [Does Mutation Testing Improve Testing Practices?](https://arxiv.org/abs/2103.07189) — empirical study of mutation testing.
6. Rauf, Troubitsyna, and Porres, [A Systematic Mapping Study of API Usability Evaluation Methods](https://doi.org/10.1016/j.cosrev.2019.05.001) — review of 47 primary studies.
7. Robinson, [Consumer-Driven Contracts](https://martinfowler.com/articles/consumerDrivenContracts.html) — identifying and protecting consumer expectations.
8. Bloch, [How to Design a Good API and Why It Matters](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/32713.pdf) — practical API-design principles.
9. AWS Builders’ Library, [Making Retries Safe with Idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/).
10. Yuan et al., [Simple Testing Can Prevent Most Critical Failures](https://www.usenix.org/conference/osdi14/technical-sessions/presentation/yuan) — study of distributed-system production failures.

### Operational and security guidance

11. OWASP, [Software Supply Chain Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Software_Supply_Chain_Security_Cheat_Sheet.html).
12. SLSA, [Build Requirements](https://slsa.dev/spec/latest/build-requirements).
13. Google SRE, [The Evolving SRE Engagement Model](https://sre.google/sre-book/evolving-sre-engagement-model/) — production-readiness reviews.