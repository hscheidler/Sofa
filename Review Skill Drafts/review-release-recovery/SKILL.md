---
name: review-release-recovery
description: Review deployment, schema migration, rollback or roll-forward, and recovery for an existing or changed bounded release path.
---

# Review release and recovery

Trace a specified release from an identified artifact to production and
recovery. Focus on safe change and reversible or repairable outcomes.
For a change review, compare base and head release and recovery behavior,
including affected configurations and migration paths beyond the diff.
Distinguish introduced or exposed risks from pre-existing or unverified issues.

1. Identify deployment stages, versions, configuration, migration steps,
   health gates, and who can initiate or approve them. Trace the actual path,
   not only the documented procedure.
2. Examine partial rollout, mixed versions, failed migrations, interrupted
   deployment, and configuration changes. Identify blast radius and whether
   failures are detected before wider rollout.
3. Trace rollback or roll-forward, including compatibility with data and
   schema changes. Check whether recovery steps and backups are actually
   tested and whether restoration meets stated requirements.
4. Compare runbooks and tests with implementation and available operational
   evidence. Record manual steps, missing permissions, and unknown outcomes.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
material finding with release or failure scenario, expected and observed
behavior, precise evidence, consequence, confidence, and a fix or next
investigation. End with release paths checked and evidence gaps. Do not deploy,
roll back, or modify data unless explicitly authorized.
