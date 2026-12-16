"""Gate routing sensors live in tests/sofa/test_gates.py and tests/sofa/test_gate_refusal_sensor.py.

The two positive cases that lived here duplicated PersonOnlyGateQuestionTest
and MergeApprovalOpenDecisionGuard in tests/sofa/test_gates.py with a strict
subset of their assertions, so every edit to the gate() contract had to be
made twice and the weaker copy could silently lag. One authoritative module
per surface: test_gates.py pins the 'Only a person can decide: ' question and
the merge approval recording (C4, C11); test_gate_refusal_sensor.py pins the
fail-closed refusal of a resume outside PERSON_ONLY_GATES.
"""
