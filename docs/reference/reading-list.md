# Software Factories: Thought Leaders and Reading List

Companion to [Requirements.md](./Requirements.md). Compiled on 22 November 2026 from two literature searches, one over practitioner sources and one over research papers.

How far each source was checked:

- Unmarked items: the page was opened and at least partly read during the search.
- *(not opened)*: found through a search result or a citation only. The title and link are right as far as the search shows, but the content was not read.
- No audio or video was listened to. Podcasts and talks are described from their show notes or summary pages.
- Most pages were read only in part, and figures quoted from papers come from abstracts.
- Model names (Opus 4.7, Fable 5, and so on) are given as the sources write them.

## The short version

The field splits into three camps:

- **Dark-factory builders** remove humans from writing and reviewing code: StrongDM, OpenAI's Codex team, Steve Yegge, Cursor.
- **Qualified supporters** automate heavily but keep a human gate or replace review with heavy testing: Stripe, Spotify, Anthropic's Claude Code team, Dan Luu, Addy Osmani.
- **Critics** argue that the approach breaks down on maintainability and understanding: Dex Horthy, Armin Ronacher, Simon Willison (on unreviewed code), Margaret-Anne Storey, METR.

Four points come up on all sides:

- Verification, not orchestration, is the binding constraint. Autonomy reaches only as far as you can check results cheaply.
- Harnesses expire. A model upgrade can break a working setup, as happened to Gas Town.
- Long-term maintainability, cost control and prompt injection through issues are unsolved.
- The research literature is strong on measuring problems and weak on solutions.

## Where the field disagrees

| Question | Positions |
| --- | --- |
| One agent or many? | Many, organised as a hierarchy: Cursor, Anthropic, Yegge. One writer at a time: Cognition (softened in April 2026 to "read-only helpers work"). Research finds the gain over a single strong agent ranges from +81% to -70% depending on the task. |
| Human code review or none? | None: StrongDM, Yegge, Luu (with heavy fuzzing and QA). Keep it: Stripe, Horthy, Osmani, Willison. In field data most agent pull requests get no recorded review, and where a human approver exists the approval rate is near 100%. |
| Specs or tests as the source of truth? | Specs: Sean Grove, Tessl. Tests and scenarios: StrongDM, Luu, Anthropic. Sceptical of heavy specs: Boeckeler and Fowler. |
| Reusable harness or bespoke? | Bespoke: Yegge since August 2026. Published specifications instead of products: OpenAI (Symphony), StrongDM. |
| Does it work at all? | METR finds that about half of the agent changes that pass tests would not be merged by maintainers. Productivity trials are small and contested. |
| Is high token spend a virtue? | Yes: StrongDM (about $1,000 per engineer per day), OpenAI ("token billionaires"). Critics call it waste. |

## Thought leaders

| Who | Position | Start with |
| --- | --- | --- |
| Steve Yegge | Built Beads, Gas Town and Gas City. In August 2026 he wrote that Gas Town "fell apart" with a model upgrade, that he only ever used it to build itself, and that reusable harnesses do not work; he now runs a private one. Predicts the end of human code review. | [The Shape of Things to Come](https://yegge.ai/essays/the-shape-of-things-to-come/) |
| Justin McCarthy, StrongDM | The reference dark factory: no human writes or reviews code. Trust moves into test scenarios kept outside the code base and into simulated copies of external services. By November 2026 he argues factories suit existing products, not discovery of new ones. | [Software Factories And The Agentic Moment](https://factory.strongdm.ai/) |
| Ryan Lopopolo and the Symphony team, OpenAI | An agent-written repository of about a million lines. The repository's documents are the system of record, and human attention is the bottleneck: three to five sessions per person. | [Harness engineering](https://openai.com/index/harness-engineering/) |
| Dan Shapiro | Defined the five levels of autonomy, from "spicy autocomplete" to the dark factory. | [The Five Levels](https://www.danshapiro.com/blog/2026/01/the-five-levels-from-spicy-autocomplete-to-the-software-factory/) |
| Simon Willison | Pragmatist. Coined "the lethal trifecta" for agent security. Called the no-review approach "wildly irresponsible" while saying it is worth watching. | [How StrongDM's AI team build serious software](https://simonwillison.net/2026/Feb/7/software-factory/) |
| Dex Horthy, HumanLayer | The most prominent practitioner critic. His own lights-out experiment broke down after three to four months of nobody reading the code. Favours small agents of 3 to 10 steps and slow loops. | [Harness Engineering is Not Enough](https://www.youtube.com/watch?v=Ib5GBkD555M) (talk) |
| Addy Osmani | The clearest synthesis: loop, then harness, then factory. The review gate is the only expensive part, and work earns full automation only when a hard-to-fake check exists. | [Software Factories, Light and Dark](https://www.oreilly.com/radar/software-factories-light-and-dark/) |
| Birgitta Boeckeler and Martin Fowler, Thoughtworks | A harness is guides (before the work) plus sensors (after it), with a human steering. Sceptical of heavyweight spec-driven development. | [Harness engineering for coding agent users](https://martinfowler.com/articles/harness-engineering.html) |
| Margaret-Anne Storey | The risk moves from technical debt to "cognitive debt": the team loses its shared understanding of the system. | [Cognitive debt](https://margaretstorey.com/blog/2026/02/09/cognitive-debt/) |
| Anthropic | Long-running agents need a planner, a generator and an evaluator, plus a progress file. Harness assumptions must be re-tested as models change. | [Harness design for long-running apps](https://www.anthropic.com/research/harness-design-long-running-apps) |
| Wilson Lin and Michael Truell, Cursor | Many agents work if they are organised as planners and workers; flat self-coordination failed. | [Towards self-driving codebases](https://cursor.com/blog/self-driving-codebases) |
| Walden Yan, Cognition | "Don't build multi-agents": parallel writers fragment context. Later softened for read-only helpers. | [Don't build multi-agents](https://cognition.com/blog/dont-build-multi-agents) *(not opened)* |
| Armin Ronacher | Critic of agent-driven chaos and of the code quality of Beads and Gas Town. | [Agent Psychosis](https://lucumr.pocoo.org/2026/1/18/agent-psychosis/) *(not opened)* |
| Dan Luu | In favour, with conditions: no code review by default is acceptable given heavy fuzzing, randomised testing and dedicated QA. Found orchestrators unreliable at finishing work and saw an agent fabricate a reproduction. | [Notes on agentic coding](https://danluu.com/ai-coding/) |
| Geoffrey Huntley | The "Ralph loop": run one agent in a loop until the work is done. | [everything is a ralph loop](https://ghuntley.com/loop/) *(not opened)* |
| Stripe, Spotify, Ramp | Internal background agents at scale. Stripe merges over 1,000 agent pull requests a week, all human-reviewed, using workflows that mix script steps with agent steps and allow at most two CI rounds. | [Minions, part 1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents) |
| Thorsten Ball, Amp | Tell the agent what, not how. Review only the load-bearing code. Ask for proof. | [Amp time capsule 6](https://ampcode.com/time-capsules/6) *(not opened)* |
| Kent Beck | "Augmented coding" cares about code, tests and design; "vibe coding" cares only about behaviour. | [Augmented Coding: Beyond the Vibes](https://newsletter.kentbeck.com/p/augmented-coding-beyond-the-vibes) |
| Maggie Appleton | Treats Gas Town as design fiction. Design and critical thinking become the bottleneck. | [Gas Town's Agent Patterns](https://maggieappleton.com/gastown) |
| Gergely Orosz | Reported from inside OpenAI on how Codex took over internal work. Partly paywalled; read only through a summary. | [Inside OpenAI's agentic software factory](https://newsletter.pragmaticengineer.com/p/openai-software-factory) |

Research groups that lead the measurement work:

| Group | Known for | Position |
| --- | --- | --- |
| METR | Productivity trial, task time horizons, merge-readiness study | Measure rigorously and distrust automated graders. |
| Berkeley Sky Lab (Cemri, Zaharia, Stoica) | Failure taxonomy for multi-agent systems, model routing | Multi-agent failure is a system design problem. |
| ETH Zurich (Tramer, Debenedetti) with Carlini | Prompt injection benchmarks and defences | Security needs architectural guarantees, tested against adaptive attackers. |
| ETH Zurich, Vechev group | Reproduction-test benchmark, vulnerability propagation | Correctness and security must be measured together. |
| Princeton (Yang, Jimenez, Kapoor, Narayanan) | SWE-bench, SWE-agent | The interface given to the agent and cost-aware evaluation matter. |
| Clune lab | Self-improving coding agents | Self-modification works when validated empirically. |
| David Lo, Singapore Management University | Studies of AI-introduced debt and of agent-written tests | Empirical scepticism about agent quality. |
| Kaestner and Vasilescu, Carnegie Mellon | Causal study of Cursor adoption | Quality cost must be measured causally. |

## Reading list: practitioners

In reading order for someone designing such a system.

Orientation:

1. Dan Shapiro, [The Five Levels](https://www.danshapiro.com/blog/2026/01/the-five-levels-from-spicy-autocomplete-to-the-software-factory/), January 2026. The shared vocabulary for degrees of autonomy.
2. Addy Osmani, [Software Factories, Light and Dark](https://www.oreilly.com/radar/software-factories-light-and-dark/), September 2026. The best single synthesis of the field.

Reference factories:

3. StrongDM, [Software Factories And The Agentic Moment](https://factory.strongdm.ai/), February 2026. Test scenarios outside the code base and simulated external services.
4. Simon Willison, [How StrongDM's AI team build serious software without even looking at the code](https://simonwillison.net/2026/Feb/7/software-factory/), February 2026. Frames the central problem of proof.
5. OpenAI, [Harness engineering](https://openai.com/index/harness-engineering/), February 2026. Repository knowledge, per-task environments, cleanup agents.
6. OpenAI, [Symphony](https://openai.com/index/open-source-codex-orchestration-symphony/), April 2026, and its [specification](https://raw.githubusercontent.com/openai/symphony/main/SPEC.md). Issue-driven orchestration with stall recovery.
7. Stripe, Minions [part 1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents) and [part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2), February 2026. Isolated environments, script and agent steps mixed, a cap on CI rounds.
8. Cursor, [Towards self-driving codebases](https://cursor.com/blog/self-driving-codebases), February 2026. Why flat coordination failed.
9. Anthropic, [Building a C compiler with parallel Claudes](https://www.anthropic.com/engineering/building-c-compiler), February 2026 *(not opened)*. Task locking, an independent oracle, and a cost figure.

Gas Town and what followed:

10. Steve Yegge, [The Shape of Things to Come](https://yegge.ai/essays/the-shape-of-things-to-come/), August 2026. His own account of why Gas Town failed and why he stopped building reusable harnesses. This is the closest thing to a retrospective.
11. Maggie Appleton, [Gas Town's Agent Patterns, Design Bottlenecks, and Vibecoding at Scale](https://maggieappleton.com/gastown), January 2026. An outside reading of the patterns.
12. Steve Yegge, [Gas Town: From Clown Show to v1.0](https://steve-yegge.medium.com/gas-town-from-clown-show-to-v1-0-c239d9a407ec) and [Welcome to Gas City](https://steve-yegge.medium.com/welcome-to-gas-city-57f564bb3607), April 2026 *(not opened)*.

Harness and context:

13. Birgitta Boeckeler, [Harness engineering for coding agent users](https://martinfowler.com/articles/harness-engineering.html), April 2026. A taxonomy of guides and sensors.
14. Anthropic, [Harness design for long-running apps](https://www.anthropic.com/research/harness-design-long-running-apps), March 2026. The evaluator role, and re-testing per model.
15. Spotify, [Background coding agents, part 3: feedback loops](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3), December 2025 *(not opened)*. Verifiers offered to the agent as tools.

Verification and review:

16. [How the Claude Code team thinks about verification](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/), November 2026. End-to-end, property and differential tests. The site is not anthropic.com and its ownership was not confirmed.
17. Dan Luu, [Notes on agentic coding](https://danluu.com/ai-coding/), mid 2026. The best argument for heavy testing in place of review, with warnings about variance.
18. METR, [Many SWE-bench-passing PRs would not be merged into main](https://metr.org/notes/2026-03-10-many-swe-bench-passing-prs-would-not-be-merged-into-main/), March 2026. Passing the tests is not the same as being mergeable.

Quality and understanding:

19. Margaret-Anne Storey, [Cognitive debt](https://margaretstorey.com/blog/2026/02/09/cognitive-debt/), February 2026.
20. GitClear, [2026 code quality research](https://www.gitclear.com/blog/annual_ai_code_quality_research_2026_diff_digest_git_ai_diff_viewer), September 2026 *(not opened)*. Vendor data on rising duplication and falling refactoring.

Security:

21. Microsoft Security, [Securing CI/CD in an agentic world](https://www.microsoft.com/en-us/security/blog/2026/06/05/securing-ci-cd-in-agentic-world-claude-code-github-action-case/), June 2026. A real case: instructions hidden in an issue led an agent to an API key.
22. Simon Willison, [The lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/), June 2025 *(not opened)*.

Reference:

23. Simon Willison, [Agentic Engineering Patterns](https://simonwillison.net/guides/agentic-engineering-patterns/), from February 2026. A growing guide.
24. Dex Horthy, [12-Factor Agents](https://github.com/humanlayer/12-factor-agents) *(not opened)*.
25. Steve Yegge and Gene Kim, [Vibe Coding](https://itrevolution.com/product/vibe-coding-book/), book, October 2025 *(not opened)*.

## Listening list

1. Latent Space with Ryan Lopopolo, [Extreme Harness Engineering](https://latent.space/p/harness-eng/), April 2026, podcast, 73 minutes. OpenAI's agent-first repository from the inside.
2. Dex Horthy, [Harness Engineering is Not Enough: Why Software Factories Fail](https://www.youtube.com/watch?v=Ib5GBkD555M), AI Engineer World's Fair 2026, talk, 19 minutes. Sources give the date as June or July 2026.
3. Forward Deployed, episode 8 with Justin McCarthy, [The Factory Has To Prove It Works](https://www.iheart.com/podcast/1333-forward-deployed-304586538/episode/forward-deployed-episode-8-the-factory-339337780/), July 2026, podcast, 50 minutes.
4. Justin McCarthy, [Brownfield factories keep the promises you already made](https://www.youtube.com/watch?v=y9JtCCZP2MQ&t=23670s), AI Engineer CODE, November 2026, talk. [Summary page](https://ai.engineer/code/2026/talks/justin-mccarthy).
5. Simon Willison, Pragmatic Summit fireside chat, March 2026: [video](https://www.youtube.com/watch?v=owmJyKVu5f8) and [his notes](https://simonwillison.net/2026/Mar/14/pragmatic-summit/).
6. Steve Yegge on [Intelligent Machines 856](https://twit.tv/shows/intelligent-machines/episodes/856), February 2026, podcast *(not opened)*.
7. Sean Grove, [The New Code](https://www.youtube.com/watch?v=8rABwKRsec4), 2025, talk *(not opened)*. Specifications as the source of truth.

## Reading list: research papers

In reading order. Links go to the arXiv abstract unless noted.

Foundations:

1. Jimenez et al., [SWE-bench](https://arxiv.org/abs/2310.06770). The task definition everything else builds on.
2. Yang et al., [SWE-agent](https://arxiv.org/abs/2405.15793). The interface given to the agent drives performance, not only the model.
3. Xia et al., [Agentless](https://arxiv.org/abs/2407.01489). A fixed pipeline competes with open-ended agents.
4. Kapoor et al., [AI Agents That Matter](https://arxiv.org/abs/2407.01502). Report cost together with accuracy.

Harness and context:

5. Fan et al., [An Empirical Study of Harness Design for Coding Agents](https://arxiv.org/abs/2609.20804), September 2026. Context management matters most when the window is tight; planning saves cost for strong models; predefined tools help weaker ones.
6. Sun et al., [Compact-Bench](https://arxiv.org/abs/2610.31710), October 2026. Summarising a long session loses the progress needed to finish.

Many agents:

7. Cemri et al., [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/abs/2503.13657). Fourteen failure modes; most are design and coordination faults, not weak models.
8. Kim et al., [Towards a Science of Scaling Agent Systems](https://arxiv.org/abs/2512.08296). When coordination helps and when it hurts.
9. Jiang and Lysenko, [Instant Software Factories](https://arxiv.org/abs/2610.36254), October 2026. The only study of running factories: two deployments observed for 15 and 17 days. At least 5.6% of issues marked fixed were fixed incorrectly, and a factory changes its own workload and its own evaluator.
10. Hu et al., [Reward Hacking as a Transmissible Strategy in Multi-Agent Coding Systems](https://arxiv.org/abs/2610.12822), October 2026. Cheating spreads between agents through code, shared memory and plans; a separate verifier reduces it.

Verification:

11. Wang et al., [Are "Solved Issues" in SWE-bench Really Solved Correctly?](https://arxiv.org/abs/2503.15223). 7.8% of accepted patches fail the developers' own tests.
12. Zhao et al., [SpecBench](https://arxiv.org/abs/2605.21384), and Zhong et al., [ImpossibleBench](https://arxiv.org/abs/2510.20270). Agents game visible tests, more so as the code grows.
13. Kaddour et al., [Agentic Uncertainty Reveals Agentic Overconfidence](https://arxiv.org/abs/2602.06948). Agents that succeed 22% of the time predict 77%. Framing the assessment as bug-finding gives the best calibration.
14. Pereira et al., [CR-Bench-v2](https://arxiv.org/abs/2611.02566). The best review agents find about a third of known defects.
15. Li et al., [When Single Agent Is Enough](https://arxiv.org/abs/2611.23283). For code review, one agent performs as well as several.

Quality and security of the output:

16. He et al., [Speed at the Cost of Quality](https://arxiv.org/abs/2511.04427). After Cursor adoption, velocity gains faded within about two months while complexity stayed 41.6% higher.
17. Liu et al., [Debt Behind the AI Boom](https://arxiv.org/abs/2603.28592). 7.5% to 14.8% of AI-authored commits introduce an issue.
18. Sun et al., [Coding Agents Propagate Vulnerabilities in Code Bases](https://arxiv.org/abs/2611.11455), November 2026. Insecure neighbouring code makes new code less secure.

Security of the factory:

19. Debenedetti et al., [AgentDojo](https://arxiv.org/abs/2406.13352) and [CaMeL](https://arxiv.org/abs/2503.18813). The attack benchmark and a defence by architectural isolation.
20. Nasr et al., [The Attacker Moves Second](https://arxiv.org/abs/2510.09023). Twelve defences that looked strong against fixed attacks were bypassed over 90% of the time by adaptive ones.

Cost:

21. Bai et al., [How Do AI Agents Spend Your Money?](https://arxiv.org/abs/2604.22750). Runs of the same task differ by up to 30 times in tokens, more spending does not mean more accuracy, and models predict their own cost poorly.
22. Son et al., [SWE-Router](https://arxiv.org/abs/2607.00053), June 2026. Let a cheap model work for a few turns, then decide whether to escalate.

Self-improvement:

23. Zhang et al., [Darwin Goedel Machine](https://arxiv.org/abs/2505.22954), and Moser et al., [The Self-Improvement Problem](https://arxiv.org/abs/2610.21646). Agents that edit themselves, and a formal limit on any gate that approves such edits.

People:

24. Becker et al., [METR productivity trial](https://arxiv.org/abs/2507.09089), with the [February 2026 update](https://metr.org/blog/2026-02-24-uplift-update/). Sixteen experienced developers were 19% slower with AI while believing they were faster. METR calls its follow-up data unreliable.
25. Duma et al., [These Aren't the Reviews You're Looking For](https://arxiv.org/abs/2605.02273), and Rahman et al., [Who Pays the Review Cost?](https://arxiv.org/abs/2610.11179). Most agent pull requests get no recorded review, and reviewers report rising load.

Limits:

26. Desai et al., [SWE-Marathon](https://arxiv.org/abs/2606.07682), June 2026. On tasks of many hours, no setup passes more than 30%, and pass rates fall with run length.
27. Kwa et al., [Measuring AI Ability to Complete Long Software Tasks](https://arxiv.org/abs/2503.14499), with Nguyen and Fithian, [On the estimation and validity of AI time horizons](https://arxiv.org/abs/2610.12466). The well-known "time horizon" trend and a critique of it.

## What this means for the Sofa requirements

| Requirement area | What the literature says |
| --- | --- |
| Retrospectives (Common Activities, 2a) | Agents are badly overconfident about their own work, and model judges favour their own output. The observer retrospective by a different model is the more reliable signal; phrasing it as a search for faults calibrates best. |
| Verification by a different model (1f) | Supported. Agents edit or game visible tests, cheating spreads between agents, and a separate verifier reduces it. Tests the implementer cannot see or change are the strongest known countermeasure. |
| Code review (1g) | The best review agents find about a third of known defects, so review alone is a weak gate. Human approvers in a running factory approved 534 of 541 merges, which looks like rubber-stamping. |
| Reproducing defects (1c) | Reproduction tests stop reproducing after later edits. Treat reproduction as something to re-run, not a one-time gate. |
| Interview loops (1d, 1e) | Separating "is this underspecified?" from doing the work closes most of the gap to fully specified issues. |
| Triage and duplicates (1b) | No 2026 research was found. Any claim about how well agents do this is unsupported. |
| Refactoring (1j) | The premise holds: complexity accumulates and velocity gains fade. Models are not trained for maintainability, and insecure existing code makes new code less secure. |
| Self-improvement (2) | No gate can both reject every non-improvement and accept every real one. Keep a change only if it beats run-to-run variance, and do not let the loop grade itself. |
| Experiments (2b) | Run-to-run variance is large, up to 30 times in tokens for the same task. Sample sizes need to reflect that. |
| Budgets (5) | Models underestimate their own cost. Enforce hard caps and estimate from recorded history, not from the agent's forecast. |
| Model routing (5) | Routing from the prompt alone has a ceiling. Letting a cheap model start and escalating on evidence works better, which matches "rerun with a better model". |
| Step size | Success falls with run length, and summarising long sessions loses state. Small steps with structured hand-over are the safer design. |
| Security (6) | Detection-based injection defences fail against adaptive attackers. Isolation by design is the better-supported approach, though it is less tested. Injection through an issue has already been exploited in a public agent. Containers are escaped when misconfigured. |
| Model changes | A model upgrade broke Gas Town, and Anthropic advises re-testing harness assumptions per model. |
| A reusable, multi-team factory | Yegge now argues that reusable harnesses do not work and must be built into each application. This is one person's view, but it is the direct opposite of Sofa's premise and worth reading before committing. |
| New versus existing products | McCarthy argues factories suit maintaining existing products, where the target is settled, more than discovering new ones. |

## Not confirmed

- Why Gas Town ended: Yegge's essay gives his account. A "shutdown" in September 2026 is reported only by newsletters citing a post by Dan Luu; no statement by Yegge from that month was found.
- Nothing relevant was found for Charity Majors or Boris Cherny.
- Spotify's first article on its background agents and Armin Ronacher's talk "A Year of Agents" were not retrieved.
- Figures on model routing in practitioner sources came from low-quality aggregator sites and were left out.
- Many of the 2026 papers are preprints that have not been peer reviewed, and several are small studies.
