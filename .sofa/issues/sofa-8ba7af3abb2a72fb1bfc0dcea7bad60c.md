---
schema: 1
id: sofa-8ba7af3abb2a72fb1bfc0dcea7bad60c
title: Bundle carries check commands and skill path
type: task
created: '2026-12-15T11:28:54Z'
author: sofa
source: null
external_ref: sofa:task:sofa-8ba7af3abb2a72fb1bfc0dcea7bad60c
links:
- type: parent-child
  target: sofa-r2te5afinngtobey
- type: validates
  target: sofa-5c597f7c6498cd99cc4cc411e44c8b8f
- type: validates
  target: sofa-ac9751da672613e11287b43654bbf664
- type: blocks
  target: sofa-1aabd5900de4a1bd255f0aeb5f253fb1
attachments: []
---

In bundle_for_step (src/sofa/runner.py:143-210) add bundle['check_commands'] = sofa.profile.resolve_check_plan(p) and bundle['skill_path'] = skill (the resolved versions key ending in '/'+spec['skill']+'/SKILL.md'). Additive keys only; prompt text unchanged in this task. Import resolve_check_plan from .profile inside the function like the existing load_yaml import. Invariants: every existing prompt heading and byte sequence stays; answer_schema reads only policy and must stay green. Add ProjectBriefInResearchPrompt.test_check_commands_match_the_profile comparing bundle['check_commands'] to resolve_check_plan(load_profile('sofa')) name/cmd/expect triples (lint, types, unit-tests per config/process/process.sofa.yaml:337-341). Run ScopeCheckVocabularyGuard tests unchanged to keep C9 green.
