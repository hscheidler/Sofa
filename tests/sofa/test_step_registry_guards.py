"""Table-driven guards for the one step registry (criterion c1).

The refactor must give every model step one StepSpec in
``sofa.runner.STEP_REGISTRY`` and make all four surfaces read it:
``answer_schema`` (schema keys), ``bundle_for_step`` (contract, style,
delivery mode), ``validate_step`` (edit-surface exemption) and
``result`` (delivery handling). Every case is red on the base tree,
where these surfaces are scattered literals, and green once the
registry exists; the runner proves that differentially.
"""

import unittest

import sofa.delivery as delivery
import sofa.planning as planning
import sofa.runner as runner

CATEGORY_ONLY_STEP = "separate-defects"
HUMAN_FACING_STEPS = frozenset({"adversarial-review", "review-prepare"})
EDIT_SURFACE_STEPS = frozenset({"implement", "merge-conflict"})
ANSWER_EXTRA_KEYS = frozenset({"drive_by"})
REPORT_BLOCKS = frozenset(runner.FIELDS)


def step_universe():
    """Every model step the surfaces must agree over.

    Read from the contract tables the refactor does not own, so a
    registry that drops a step cannot agree with a universe that
    still ships its contract.
    """
    return (set(planning.CONTRACTS) | set(delivery.DELIVERY_CONTRACTS)
            | set(runner.HUMAN_FACING) | set(runner.EDIT_SURFACE)
            | {CATEGORY_ONLY_STEP})


def registry():
    table = getattr(runner, "STEP_REGISTRY", None)
    if table is None:
        raise AssertionError("sofa.runner exposes no STEP_REGISTRY")
    return table


class StepRegistryAgreement(unittest.TestCase):
    """The step registry is the single source for step taxonomy."""

    def test_registry_covers_every_step_and_schema_keys_agree(self):
        specs = registry()
        self.assertEqual(set(specs), step_universe())
        for step in sorted(specs):
            schema = runner.answer_schema({"step": step})
            step_keys = set(schema["properties"]) - REPORT_BLOCKS - ANSWER_EXTRA_KEYS
            self.assertEqual(set(schema["required"]), step_keys, step)
            self.assertEqual(set(specs[step].schema_keys), step_keys, step)
        self.assertIn(
            "drive_by", runner.answer_schema({"step": "implement"})["properties"])
        for step in sorted(set(specs) - {"implement"}):
            self.assertNotIn(
                "drive_by",
                runner.answer_schema({"step": step})["properties"],
                step,
            )

    def test_registry_contract_and_delivery_mode_agree(self):
        # The elif chain below tests the planning branch first, so a shared key
        # would pass it unnoticed. Pin the shared set exactly: a shared name with
        # no resolution rule is the conflict the registry must refuse.
        self.assertEqual(
            set(planning.CONTRACTS) & set(delivery.DELIVERY_CONTRACTS),
            {"reproduce"},
            "planning and delivery contract tables share a step name",
        )
        specs = registry()
        for step in sorted(specs):
            spec = specs[step]
            if step == CATEGORY_ONLY_STEP:
                self.assertTrue(spec.contract.strip(), step)
                self.assertFalse(spec.delivery, step)
            elif step in planning.CONTRACTS:
                self.assertEqual(spec.contract, planning.CONTRACTS[step], step)
                self.assertFalse(spec.delivery, step)
            elif step in delivery.DELIVERY_CONTRACTS:
                self.assertEqual(
                    spec.contract, delivery.DELIVERY_CONTRACTS[step], step)
                self.assertTrue(spec.delivery, step)
            else:
                # Surface-only row: named by HUMAN_FACING or EDIT_SURFACE, no
                # contract table carries it, so it has no contract and
                # bundle_for_step refuses it by name.
                self.assertIn(
                    step, set(runner.HUMAN_FACING) | set(runner.EDIT_SURFACE), step)
                self.assertEqual(spec.contract, "", step)
                self.assertFalse(spec.delivery, step)
        # A shared name keeps one row per mode: the planning row above, and the
        # delivery row the caller's process-derived flag selects. Reproduce is
        # planned in internal-defect and delivered in the same process, so both
        # rows must exist and each must carry its own table's contract.
        for step in sorted(runner.SHARED_CONTRACT_STEPS):
            planned = runner._step_spec(step)
            shipped = runner._step_spec(step, delivery=True)
            self.assertEqual(planned.contract, planning.CONTRACTS[step], step)
            self.assertFalse(planned.delivery, step)
            self.assertEqual(shipped.contract, delivery.DELIVERY_CONTRACTS[step], step)
            self.assertTrue(shipped.delivery, step)

    def test_registry_refuses_a_shared_contract_table_key(self):
        # A shared key must fail the build, never be silently resolved to the
        # planning row with delivery=False.
        from diwan import Refused
        original = delivery.DELIVERY_CONTRACTS
        shared = dict(original)
        # A name with no resolution rule: a resolved shared name is excluded so
        # this case pins the refusal, not the allowed exception.
        shared[next(n for n in planning.CONTRACTS if n not in runner.SHARED_CONTRACT_STEPS)] = "Mode: shared key"
        delivery.DELIVERY_CONTRACTS = shared
        try:
            with self.assertRaises(Refused) as raised:
                runner._build_step_registry()
        finally:
            delivery.DELIVERY_CONTRACTS = original
        self.assertIn("contract tables disagree", str(raised.exception))

    def test_registry_human_facing_flags_agree_with_prompt_style(self):
        specs = registry()
        self.assertEqual(
            frozenset(s for s in specs if specs[s].human_facing),
            HUMAN_FACING_STEPS,
        )
        for step in sorted(specs):
            spec = specs[step]
            self.assertEqual(
                runner.internal_style(step),
                "" if spec.human_facing else runner.INTERNAL_STYLE,
                step,
            )

    def test_registry_edit_surface_agrees_with_the_citation_exemption(self):
        specs = registry()
        self.assertEqual(
            frozenset(s for s in specs if specs[s].edit_surface),
            EDIT_SURFACE_STEPS,
        )
        self.assertTrue(runner._edit_surface(
            {"edits": [{"path": "src/a.py", "old": "b", "new": "c"}]}))
        self.assertFalse(runner._edit_surface({"edits": "none"}))

    def test_delivery_criteria_switch_follows_the_registry(self):
        specs = registry()
        for step in sorted(s for s in step_universe() if specs[s].delivery):
            entry = {"criteria": [{"id": "1", "evidence": "e"}]}
            if step == "implement":
                kept = runner._delivery_result(dict(entry), step)
                self.assertEqual(kept["criteria"], entry["criteria"], step)
            else:
                with self.assertRaises(ValueError) as raised:
                    runner._delivery_result(dict(entry), step)
                self.assertIn("criteria", str(raised.exception), step)

    def test_delivery_flag_without_a_delivery_contract_refuses(self):
        # A delivery=True caller for a planning-only step is the flag disagreement the review
        # finding names: refuse by name, never fall back to the planning row's contract.
        from diwan import Refused
        planning_only = next(n for n in sorted(planning.CONTRACTS)
                             if n not in delivery.DELIVERY_CONTRACTS)
        planned = runner._step_spec(planning_only)
        self.assertEqual(planned.contract, planning.CONTRACTS[planning_only], planning_only)
        self.assertFalse(planned.delivery, planning_only)
        with self.assertRaises(Refused) as raised:
            runner._step_spec(planning_only, delivery=True)
        self.assertIn("no delivery contract", str(raised.exception))
        self.assertIn(planning_only, str(raised.exception))
