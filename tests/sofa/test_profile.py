"""Process profiles: the Chufu experiment (`mvp`) and the Sofa-native self-hosting
process (`sofa`) both load, validate and resolve their bound skills; project
workflows extend a shared default instead of copying it."""
import json
import unittest
from pathlib import Path

from sofa.baseline import APPLICATION, CHECKS
from sofa.profile import (load_yaml, load_profile, project_check_commands,
                          project_checks, resolve_check_plan, validate_profile)
from sofa.project_config import resolve_workflow

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "config" / "workflows"


def _vocabulary():
    """The four vocabulary files, loaded the way `load_profile` loads them."""
    voc = {}
    for name in ("estimate-bands", "risk", "severity", "priority"):
        data = load_yaml((ROOT / "config" / "process" / (name + ".yaml")).read_bytes())
        voc[name] = data["bands" if name == "estimate-bands" else "levels"]
    return voc


class ProfileTests(unittest.TestCase):
    def test_both_project_profiles_validate_and_bind_skills(self):
        for name, project in (("mvp", "chufu"), ("sofa", "sofa")):
            with self.subTest(name=name):
                p, versions = load_profile(name=name)
                self.assertEqual(p["project"], project)
                self.assertTrue(p["processes"] and p["steps"])
                self.assertTrue(any(k.endswith("/SKILL.md") for k in versions))

    def test_planning_order_declares_served_keys(self):
        """Both shipped profiles load; every `scheduling.planning_order`
        entry is a string `proc.step` with `proc` in `processes` and `step`
        in that process graph; no duplicate; nonempty. Red before the
        change: the key is absent and the read fails with `KeyError`."""
        for name in ("mvp", "sofa"):
            with self.subTest(name=name):
                p, _ = load_profile(name=name)
                order = p["scheduling"]["planning_order"]
                self.assertTrue(order, f"{name}: planning_order is empty")
                processes = {proc["name"]: proc for proc in p["processes"]}
                seen = set()
                for key in order:
                    self.assertIsInstance(key, str, f"{name}: {key!r} not a string")
                    proc, sep, step = key.partition(".")
                    self.assertTrue(sep and step and "." not in step,
                                    f"{name}: {key!r} is not a proc.step key")
                    self.assertIn(proc, processes, f"{name}: unknown process {proc!r}")
                    graph = [s.strip() for s in processes[proc]["graph"].split("->")]
                    self.assertIn(step, graph,
                                  f"{name}: {step!r} not a graph step of {proc}")
                    self.assertNotIn(key, seen,
                                     f"{name}: duplicate planning_order key {key!r}")
                    seen.add(key)

    def test_planning_order_equals_the_served_step_reversal(self):
        """The declared planning_order equals the frozen served-emission reversal.

        The oracle is a frozen literal with provenance project_planner.py:71-131:
        the planning groups are emitted forward and `reproduce` is emitted last,
        so the served reversal opens with `internal-defect.reproduce`.

        The rule this case enforces is one-directional. A profile-side
        `planning_order` edit fails here, because the frozen literal does not
        move with the profile. A planner-side emission change does not fail
        here -- neither the profile nor the literal changes -- and is caught
        only when this literal is regenerated from project_planner.py:71-131;
        pinning the literal to the live emitter is filed as separate work.
        Deriving the oracle from the same profile graphs was rejected: it
        compares the profile to a copy of itself and detects nothing, which is
        the defect this case is written against.
        """
        served = {
            "mvp": [
                "internal-defect.reproduce",
                "validate-and-merge.merge",
                "validate-and-merge.adversarial-review",
                "implement.referee",
                "implement.review-prepare",
                "implement.verify-quality",
                "implement.verify-done",
                "implement.check-build",
                "implement.implement",
                "implement.protect-tests",
                "implement.related-tasks",
                "implement.worktree",
                "imported-ktlo.plan-tasks",
                "imported-ktlo.define-done",
                "imported-ktlo.classify-indirect",
                "imported-refactoring.plan-tasks",
                "imported-refactoring.define-done",
                "imported-refactoring.classify-indirect",
                "enhancement.plan-tasks",
                "enhancement.define-done",
                "enhancement.classify",
                "unreproducible.diagnostic-coverage",
                "internal-defect.plan-tasks",
                "internal-defect.define-done",
                "internal-defect.classify",
                "internal-defect.diagnostic-coverage",
                "internal-intake.dedupe",
                "internal-intake.separate-defects",
            ],
            "sofa": [
                "internal-defect.reproduce",
                "validate-and-merge.merge",
                "validate-and-merge.adversarial-review",
                "validate-and-merge.risk-audit",
                "validate-and-merge.merge-conflict",
                "implement.referee",
                "implement.review-prepare",
                "implement.verify-quality",
                "implement.verify-done",
                "implement.check-build",
                "implement.implement",
                "implement.protect-tests",
                "implement.related-tasks",
                "implement.worktree",
                "self-improvement.compare-actual-to-estimate",
                "self-improvement.scan-retrospectives",
                "imported-ktlo.plan-tasks",
                "imported-ktlo.define-done",
                "imported-ktlo.classify-indirect",
                "imported-ktlo.assess-finding",
                "imported-refactoring.plan-tasks",
                "imported-refactoring.define-done",
                "imported-refactoring.classify-indirect",
                "enhancement.plan-tasks",
                "enhancement.define-done",
                "enhancement.classify",
                "enhancement.design",
                "enhancement.scope-check",
                "enhancement.understand-problem",
                "unreproducible.diagnostic-coverage",
                "internal-defect.plan-tasks",
                "internal-defect.define-done",
                "internal-defect.classify",
                "internal-defect.diagnostic-coverage",
                "internal-defect.bisect-blame",
                "improvement-review.review-low-value-candidates",
                "improvement-review.review-file-memory",
                "internal-intake.dedupe",
                "internal-intake.separate-defects",
            ],
        }
        for name in ("mvp", "sofa"):
            with self.subTest(name=name):
                p, _ = load_profile(name=name)
                self.assertEqual(p["scheduling"]["planning_order"], served[name])

    def test_planning_order_absent_stays_legal(self):
        """The key is optional: a profile without `scheduling.planning_order`
        still validates, so project-local profiles keep loading. Guards the
        wrong change of making the key required."""
        voc = _vocabulary()
        for name in ("mvp", "sofa"):
            with self.subTest(name=name):
                p, _ = load_profile(name=name)
                p["scheduling"].pop("planning_order", None)
                validate_profile(p, voc)

    def test_planning_order_rejects_invalid_values(self):
        """The only legal value is a nonempty list of unique `proc.step`
        strings over the declared processes and graphs: empty, duplicate,
        non-string, unknown-process and unknown-step values raise
        `ValueError` at load. Red until the validation exists."""
        voc = _vocabulary()
        p, _ = load_profile(name="mvp")
        saved = p["scheduling"].get("planning_order")
        bad = [
            [],
            ["implement"],
            ["implement.implement", "implement.implement"],
            [42],
            ["nosuch.implement"],
            ["implement.nosuch"],
        ]
        for order in bad:
            with self.subTest(order=order):
                p["scheduling"]["planning_order"] = order
                try:
                    with self.assertRaises(ValueError):
                        validate_profile(p, voc)
                finally:
                    if saved is None:
                        p["scheduling"].pop("planning_order", None)
                    else:
                        p["scheduling"]["planning_order"] = saved

    def test_sofa_native_template_extends_the_default(self):
        p, _ = load_profile(name="sofa")
        raw = json.loads((EXAMPLES / "sofa-native.json").read_text())
        self.assertEqual(raw.get("extends"), "shared:default.json")
        resolved = resolve_workflow(EXAMPLES / "sofa-native.json")
        self.assertEqual(resolved["profile"], "sofa")
        declared = {proc["name"] for proc in p["processes"]}
        self.assertTrue(set(resolved["processes"]) <= declared)
        for proc in ("internal-intake", "internal-defect", "enhancement", "imported-refactoring",
                     "imported-ktlo", "implement", "validate-and-merge"):
            self.assertIn(proc, resolved["processes"])

    def test_sofa_workflow_is_selectable_by_init(self):
        """`sofa init --workflow sofa` binds the Sofa-native workflow and the hosted implementer/verifier
        plus the local classifier."""
        import contextlib
        import io
        import json
        import tempfile
        from unittest import mock

        from sofa.project_config import (DEFAULT_CLASSIFIER, DEFAULT_IMPLEMENTER, DEFAULT_VERIFIER,
                                         initialize_config, load_workflow)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, home = root / "repo", root / "home"
            repo.mkdir()
            home.mkdir()
            gateway = "http://127.0.0.1:4123/v1"
            answers = [gateway, DEFAULT_IMPLEMENTER, DEFAULT_VERIFIER, DEFAULT_CLASSIFIER,
                       "owner", "120", "15", "20", "20", "yes"]
            inventory = {DEFAULT_IMPLEMENTER: {}, DEFAULT_VERIFIER: {}, DEFAULT_CLASSIFIER: {}}
            with mock.patch.dict("os.environ", {"HOME": str(home), "XDG_STATE_HOME": str(home / "state")}), \
                    mock.patch("sofa.project_config.shutil.which", return_value="/usr/bin/opencode"), \
                    mock.patch("sofa.project_config.model_inventory", return_value=inventory), \
                    mock.patch("sofa.project_config.prompt", side_effect=answers):
                with contextlib.redirect_stdout(io.StringIO()):
                    initialize_config(repo, "sofa")
            cfg, template, _shared = load_workflow(repo)
            self.assertEqual(cfg["workflow"], "sofa-native.json")
            self.assertEqual(template["profile"], "sofa")
            self.assertTrue((repo/".sofa"/"sofa-native.json").is_file())
            self.assertEqual(cfg["models"]["planner"], DEFAULT_IMPLEMENTER)
            self.assertEqual(cfg["models"]["verifier"], DEFAULT_VERIFIER)
            operator, = (home / "state").glob("sofa/projects/*/operator.json")
            op = json.loads(operator.read_text())
            # The binding names pools and carries no model/verifier_model/classifier_model mirror
            # (c10-pools-written); the role alias is derived from pools, never from a kept copy.
            self.assertEqual(op["base"], gateway)
            self.assertEqual(op["pools"]["implementation"], [DEFAULT_IMPLEMENTER])
            self.assertEqual(op["pools"]["verification"], [DEFAULT_VERIFIER])
            self.assertEqual(op["pools"]["classification"], [DEFAULT_CLASSIFIER])
            self.assertEqual(op["pools"]["decision"], [DEFAULT_IMPLEMENTER, DEFAULT_VERIFIER])
            for alias_key in ("model", "verifier_model", "classifier_model"):
                self.assertNotIn(alias_key, op)
            self.assertEqual((op["classifier_input_usd_per_token"], op["classifier_output_usd_per_token"]), (0, 0))
            self.assertTrue(op["verifier_input_usd_per_token"] > 0)

    def test_init_rejects_invalid_budget_limits_and_writes_nothing(self):
        """c2-invalid-limits: init prompts soft then hard USD limits and raises
        `ValueError` for a non-numeric, non-finite, non-positive or soft>hard answer before
        any state is written: no `.sofa/project.json` and no operator.json.
        Guards the wrong change of accepting limit answers without the
        numeric/positive/soft<=hard validation, validating only after the
        writes, or rejecting every answer. Red until the limit prompts
        exist."""
        import contextlib
        import io
        import tempfile
        from unittest import mock

        from sofa.project_config import (DEFAULT_CLASSIFIER, DEFAULT_IMPLEMENTER,
                                         DEFAULT_VERIFIER, initialize_config)

        for soft, hard, accepted in (("30", "20", False), ("abc", "20", False),
                                     ("0", "20", False), ("inf", "20", False),
                                     ("20", "20", True)):
            with self.subTest(soft=soft, hard=hard):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    repo, home = root / "repo", root / "home"
                    repo.mkdir()
                    home.mkdir()
                    inventory = {DEFAULT_IMPLEMENTER: {}, DEFAULT_VERIFIER: {},
                                 DEFAULT_CLASSIFIER: {}}

                    def reply(label, default, soft=soft, hard=hard):
                        text = label.lower()
                        if "soft" in text:
                            return soft
                        if "hard" in text:
                            return hard
                        if "save these settings" in text:
                            return "yes"
                        if "implementer model" in text:
                            return DEFAULT_IMPLEMENTER
                        if "verifier model" in text:
                            return DEFAULT_VERIFIER
                        if "gateway" in text:
                            return "http://127.0.0.1:4123/v1"
                        if "classifier" in text:
                            return DEFAULT_CLASSIFIER
                        if "owner" in text:
                            return "owner"
                        if "reserve" in text:
                            return "15"
                        if "timeout" in text:
                            return "120"
                        return str(default)

                    with mock.patch.dict("os.environ", {"HOME": str(home),
                                                        "XDG_STATE_HOME": str(home / "state")}), \
                            mock.patch("sofa.project_config.shutil.which", return_value="/usr/bin/opencode"), \
                            mock.patch("sofa.project_config.model_inventory", return_value=inventory), \
                            mock.patch("sofa.project_config.prompt", side_effect=reply):
                        with contextlib.redirect_stdout(io.StringIO()):
                            if accepted:
                                initialize_config(repo, "sofa")
                            else:
                                with self.assertRaises(ValueError):
                                    initialize_config(repo, "sofa")
                    if accepted:
                        # An accepted pair pins the reuse of operator.positive: a rule
                        # that rejects every amount would make the cases above pass.
                        operator, = (home / "state").glob("sofa/projects/*/operator.json")
                        written = json.loads(operator.read_text())
                        self.assertEqual((written["soft_limit_usd"], written["hard_limit_usd"]),
                                         (float(soft), float(hard)))
                        self.assertTrue((repo / ".sofa" / "project.json").is_file())
                    else:
                        self.assertFalse((repo / ".sofa" / "project.json").exists())
                        self.assertEqual(list((home / "state").glob("sofa/projects/*/operator.json")), [])

    def test_init_defaults_limit_prompts_from_a_matching_prior_binding(self):
        """Prior operator.json limits are offered as soft/hard prompt defaults
        only when (base, model) match the new binding; a fresh binding has no
        default to accept and a mismatched prior binding must not lend its
        limits. Pins the carry-over touchpoint project_config.py:399-402 and
        the written soft/hard values in operator.json."""
        import contextlib
        import io
        import tempfile
        from unittest import mock

        from sofa.project_config import (DEFAULT_CLASSIFIER, DEFAULT_IMPLEMENTER,
                                         DEFAULT_VERIFIER, initialize_config)

        gateway = "http://127.0.0.1:4123/v1"
        inventory = {DEFAULT_IMPLEMENTER: {}, DEFAULT_VERIFIER: {}, DEFAULT_CLASSIFIER: {}}
        soft_label = "Soft budget limit in USD (warn when exceeded)"
        hard_label = "Hard budget limit in USD (stop before spend)"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, home = root / "repo", root / "home"
            repo.mkdir()
            home.mkdir()

            def init(answers):
                with mock.patch.dict("os.environ",
                                     {"HOME": str(home),
                                      "XDG_STATE_HOME": str(home / "state")}), \
                        mock.patch("sofa.project_config.shutil.which",
                                   return_value="/usr/bin/opencode"), \
                        mock.patch("sofa.project_config.model_inventory",
                                   return_value=inventory), \
                        mock.patch("sofa.project_config.prompt",
                                   side_effect=answers) as asked:
                    with contextlib.redirect_stdout(io.StringIO()):
                        initialize_config(repo, "sofa")
                return {call.args[0]: call.args[1] for call in asked.call_args_list}

            init([gateway, DEFAULT_IMPLEMENTER, DEFAULT_VERIFIER, DEFAULT_CLASSIFIER,
                  "owner", "120", "15", "20", "25", "yes"])
            operator, = (home / "state").glob("sofa/projects/*/operator.json")
            written = json.loads(operator.read_text())
            self.assertEqual((written["soft_limit_usd"], written["hard_limit_usd"]), (20, 25))

            defaults = init([gateway, DEFAULT_IMPLEMENTER, DEFAULT_VERIFIER, DEFAULT_CLASSIFIER,
                             "owner", "120", "15", "20", "25", "yes"])
            self.assertEqual(defaults[soft_label], 20)
            self.assertEqual(defaults[hard_label], 25)

            defaults = init([gateway, DEFAULT_VERIFIER, DEFAULT_IMPLEMENTER, DEFAULT_CLASSIFIER,
                             "owner", "120", "15", "20", "25", "yes"])
            self.assertEqual(defaults[soft_label], "")
            self.assertEqual(defaults[hard_label], "")

    def test_init_rerun_empty_limit_answers_apply_the_carried_defaults(self):
        """c1-empty-answer-carry-over: rerunning init with the same base and
        model and answering the soft/hard prompts with an empty string makes
        the real `prompt` normalisation (project_config.py:298-301) apply the
        carried prior limits: the second init writes soft_limit_usd=20.0 and
        hard_limit_usd=25.0 and raises no `ValueError`. `builtins.input` is
        patched instead of `sofa.project_config.prompt` because the
        neighbouring cases mock `prompt` itself and stay green if the
        empty-answer normalisation regresses."""
        import contextlib
        import io
        import tempfile
        from unittest import mock

        from sofa.project_config import (DEFAULT_CLASSIFIER, DEFAULT_IMPLEMENTER,
                                         DEFAULT_VERIFIER, initialize_config)

        gateway = "http://127.0.0.1:4123/v1"
        inventory = {DEFAULT_IMPLEMENTER: {}, DEFAULT_VERIFIER: {}, DEFAULT_CLASSIFIER: {}}
        questions = []
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, home = root / "repo", root / "home"
            repo.mkdir()
            home.mkdir()
            limits = {"soft": "20", "hard": "25"}

            def answer(question):
                text = question.lower()
                if "soft" in text:
                    return limits["soft"]
                if "hard" in text:
                    return limits["hard"]
                if "save these settings" in text:
                    return "yes"
                if "implementer model" in text:
                    return DEFAULT_IMPLEMENTER
                if "verifier model" in text:
                    return DEFAULT_VERIFIER
                if "gateway" in text:
                    return gateway
                if "classifier" in text:
                    return DEFAULT_CLASSIFIER
                if "owner" in text:
                    return "owner"
                if "reserve" in text:
                    return "15"
                if "timeout" in text:
                    return "120"
                raise AssertionError(f"unexpected prompt: {question}")

            def run_init():
                with mock.patch.dict("os.environ",
                                     {"HOME": str(home),
                                      "XDG_STATE_HOME": str(home / "state")}), \
                        mock.patch("sofa.project_config.shutil.which",
                                   return_value="/usr/bin/opencode"), \
                        mock.patch("sofa.project_config.model_inventory",
                                   return_value=inventory), \
                        mock.patch("builtins.input", side_effect=answer) as asked:
                    with contextlib.redirect_stdout(io.StringIO()):
                        initialize_config(repo, "sofa")
                questions.extend(str(call.args[0]) for call in asked.call_args_list)

            run_init()
            operator, = (home / "state").glob("sofa/projects/*/operator.json")
            written = json.loads(operator.read_text())
            self.assertEqual((written["soft_limit_usd"], written["hard_limit_usd"]), (20, 25))

            # An empty answer is not a rejected answer: the carried defaults
            # from the matching prior binding (20/25) must still be written,
            # not raise ValueError for an unparsable amount.
            limits["soft"] = ""
            limits["hard"] = ""
            run_init()
            operator, = (home / "state").glob("sofa/projects/*/operator.json")
            written = json.loads(operator.read_text())
            self.assertEqual((written["soft_limit_usd"], written["hard_limit_usd"]),
                             (20.0, 25.0))
            lowered = [q.lower() for q in questions]
            self.assertTrue(any("soft" in q for q in lowered))
            self.assertTrue(any("hard" in q for q in lowered))

    def test_init_sizes_ledger_from_budget_binding(self):
        """c1-fresh-init-pool: a fresh `sofa init` sizes the ledger pool from the
        operator's answered budget limits, not from the ledger bootstrap
        constant: for answers soft=20, hard=20 the pool is soft==hard==20*10**12
        and operator.json records soft_limit_usd==hard_limit_usd==20. Red until
        `Ledger.create` receives the resolved limits (project_config.py:431);
        green after."""
        import contextlib
        import io
        import tempfile
        from unittest import mock

        from diwan import report

        from sofa.project_config import (DEFAULT_CLASSIFIER, DEFAULT_IMPLEMENTER,
                                         DEFAULT_VERIFIER, initialize_config,
                                         ledger_path)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, home = root / "repo", root / "home"
            repo.mkdir()
            home.mkdir()
            answers = ["http://127.0.0.1:4123/v1", DEFAULT_IMPLEMENTER, DEFAULT_VERIFIER,
                       DEFAULT_CLASSIFIER, "owner", "120", "15", "20", "20", "yes"]
            inventory = {DEFAULT_IMPLEMENTER: {}, DEFAULT_VERIFIER: {}, DEFAULT_CLASSIFIER: {}}
            with mock.patch.dict("os.environ", {"HOME": str(home), "XDG_STATE_HOME": str(home / "state")}), \
                    mock.patch("sofa.project_config.shutil.which", return_value="/usr/bin/opencode"), \
                    mock.patch("sofa.project_config.model_inventory", return_value=inventory), \
                    mock.patch("sofa.project_config.prompt", side_effect=answers):
                with contextlib.redirect_stdout(io.StringIO()):
                    initialize_config(repo, "sofa")
            pool = report(ledger_path(repo))["pool"]
            self.assertEqual((pool["soft"], pool["hard"]), (20 * 10**12, 20 * 10**12))
            operator, = (home / "state").glob("sofa/projects/*/operator.json")
            written = json.loads(operator.read_text())
            self.assertEqual((written["soft_limit_usd"], written["hard_limit_usd"]), (20, 20))

    def test_init_rerun_accepts_carried_limit_defaults(self):
        """c3-rerun-carries-limits: rerunning init with the same base and model,
        answering the soft/hard prompts empty (the operator accepts the carried
        default), reuses the previous operator.json limits: 20/25 stay 20/25.
        Pins the carry-over at project_config.py:399-402; dropping it leaves the
        empty answers without a default and the rerun raises."""
        import contextlib
        import io
        import tempfile
        from unittest import mock

        from sofa.project_config import (DEFAULT_CLASSIFIER, DEFAULT_IMPLEMENTER,
                                         DEFAULT_VERIFIER, initialize_config)

        gateway = "http://127.0.0.1:4123/v1"
        inventory = {DEFAULT_IMPLEMENTER: {}, DEFAULT_VERIFIER: {}, DEFAULT_CLASSIFIER: {}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, home = root / "repo", root / "home"
            repo.mkdir()
            home.mkdir()

            def init(prompt_answers):
                with mock.patch.dict("os.environ", {"HOME": str(home),
                                                    "XDG_STATE_HOME": str(home / "state")}), \
                        mock.patch("sofa.project_config.shutil.which",
                                   return_value="/usr/bin/opencode"), \
                        mock.patch("sofa.project_config.model_inventory",
                                   return_value=inventory), \
                        mock.patch("sofa.project_config.prompt",
                                   side_effect=prompt_answers):
                    with contextlib.redirect_stdout(io.StringIO()):
                        initialize_config(repo, "sofa")

            init([gateway, DEFAULT_IMPLEMENTER, DEFAULT_VERIFIER, DEFAULT_CLASSIFIER,
                  "owner", "120", "15", "20", "25", "yes"])
            operator, = (home / "state").glob("sofa/projects/*/operator.json")
            written = json.loads(operator.read_text())
            self.assertEqual((written["soft_limit_usd"], written["hard_limit_usd"]), (20, 25))

            def accept_defaults(label, default):
                text = label.lower()
                if "gateway" in text:
                    return gateway
                if "soft" in text or "hard" in text:
                    return str(default)  # an empty answer accepts the prompt's default
                if "save these settings" in text:
                    return "yes"
                return str(default)

            init(accept_defaults)
            operator, = (home / "state").glob("sofa/projects/*/operator.json")
            written = json.loads(operator.read_text())
            self.assertEqual((written["soft_limit_usd"], written["hard_limit_usd"]), (20, 25))

    def test_init_rerun_never_resizes_an_existing_ledger_pool(self):
        """rerun-never-resizes-pool: a rerun on an existing ledger writes the
        newly answered limits to operator.json but never resizes the pool the
        first init created: `Ledger.create` stays inside the `db.exists()`
        guard (project_config.py:477-481), so the pool (soft, hard) read back
        via diwan.report equals the first-init snapshot. Guards the wrong
        change of calling `Ledger.create` outside the guard, which raises on
        an existing ledger instead of keeping the approved pool."""
        import contextlib
        import io
        import tempfile
        from unittest import mock

        from diwan import report

        from sofa.project_config import (DEFAULT_CLASSIFIER, DEFAULT_IMPLEMENTER,
                                         DEFAULT_VERIFIER, initialize_config,
                                         ledger_path)

        gateway = "http://127.0.0.1:4123/v1"
        inventory = {DEFAULT_IMPLEMENTER: {}, DEFAULT_VERIFIER: {}, DEFAULT_CLASSIFIER: {}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, home = root / "repo", root / "home"
            repo.mkdir()
            home.mkdir()

            def init(answers):
                with mock.patch.dict("os.environ", {"HOME": str(home),
                                                    "XDG_STATE_HOME": str(home / "state")}), \
                        mock.patch("sofa.project_config.shutil.which",
                                   return_value="/usr/bin/opencode"), \
                        mock.patch("sofa.project_config.model_inventory",
                                   return_value=inventory), \
                        mock.patch("sofa.project_config.prompt",
                                   side_effect=answers):
                    with contextlib.redirect_stdout(io.StringIO()):
                        initialize_config(repo, "sofa")

            init([gateway, DEFAULT_IMPLEMENTER, DEFAULT_VERIFIER, DEFAULT_CLASSIFIER,
                  "owner", "120", "15", "20", "25", "yes"])
            self.assertTrue(ledger_path(repo).is_file())
            first = report(ledger_path(repo))["pool"]
            snapshot = (first["soft"], first["hard"])

            init([gateway, DEFAULT_IMPLEMENTER, DEFAULT_VERIFIER, DEFAULT_CLASSIFIER,
                  "owner", "120", "15", "50", "50", "yes"])
            operator, = (home / "state").glob("sofa/projects/*/operator.json")
            written = json.loads(operator.read_text())
            self.assertEqual((written["soft_limit_usd"], written["hard_limit_usd"]),
                             (50.0, 50.0))
            after = report(ledger_path(repo))["pool"]
            self.assertEqual((after["soft"], after["hard"]), snapshot)

    def test_chufu_workflow_customizes_the_default_by_reference(self):
        resolved = resolve_workflow(EXAMPLES / "chufu-intake.json")
        self.assertEqual(resolved["profile"], "mvp")
        # The shared default still carries the factory producers; Chufu excludes them.
        self.assertIn("ktlo-producer", resolve_workflow(EXAMPLES / "default.json")["processes"])
        self.assertNotIn("ktlo-producer", resolved["processes"])
        self.assertIn("internal-intake", resolved["processes"])

    def test_sofa_profile_retry_defaults_unchanged(self):
        """c14-guard-profile: the shipped sofa profile keeps its declared
        infrastructure-retry contract. `step_defaults.retry` stays
        {max: 1, delays: []} (infrastructure attempts, not corrective rounds)
        and the per-step {max, delays} overrides keep their reviewed values:
        separate-defects 3x[1m, 5m], reproduce 2x[10m], define-done
        3x[5m, 15m]. Guards the wrong change of altering a max, dropping or
        reordering a delay ladder, or losing the {max, delays} mapping shape
        at load."""
        p, _ = load_profile(name="sofa")
        self.assertEqual(p["step_defaults"]["retry"], {"max": 1, "delays": []})
        steps = p["steps"]
        self.assertEqual(steps["separate-defects"]["retry"],
                         {"max": 3, "delays": ["1m", "5m"]})
        self.assertEqual(steps["reproduce"]["retry"],
                         {"max": 2, "delays": ["10m"]})
        self.assertEqual(steps["define-done"]["retry"],
                         {"max": 3, "delays": ["5m", "15m"]})

    def test_sofa_profile_declares_memory_and_checks(self):
        p, _ = load_profile(name="sofa")
        self.assertEqual(p["project_memory"]["source"], "memory-notes")
        # c9: the required list names exactly the four committed notes under
        # .sofa/memory; exact-list equality fails a partial rename, a leftover
        # stale key or a retargeted rename.
        self.assertEqual(p["project_memory"]["required"],
                         ["architecture", "inventory", "conventions",
                          "build-and-check-commands"])
        self.assertIn("project_memory", p["steps"]["implement"]["requires"])
        commands = {c["name"]: c["cmd"] for c in p["project_checks"]["sofa"]["commands"]}
        self.assertIn("unit-tests", commands)
        self.assertIn("ruff", commands["lint"])
        self.assertIn("mypy", commands["types"])

    def test_sofa_profile_required_memory_keys_are_the_renamed_notes(self):
        """c9 guard: the sofa profile requires exactly the renamed keys.

        The committed graph holds architecture, inventory, conventions and
        build-and-check-commands notes under .sofa/memory; the profile's
        project_memory.required must name those four keys and no others.
        Exact-list equality fails a partial rename, a leftover stale key and
        a retargeted rename. Red on the base tree, which still carries the
        stale required names.
        """
        p, _ = load_profile(name="sofa")
        self.assertEqual(p["project_memory"]["required"],
                         ["architecture", "inventory", "conventions",
                          "build-and-check-commands"])

    def test_sofa_profile_config_drops_the_stale_memory_claims(self):
        """c6 guard: the profile config states where memory lives.

        The replaced comments must not keep the stale claims that memory is
        held as Beads memories or that no memory graph is populated: the
        required notes live on disk and are read through the store. Red on
        the base tree, which still carries both claims.
        """
        config = (ROOT / "config" / "process" / "process.sofa.yaml").read_text(
            encoding="utf-8")
        self.assertNotIn("Beads memories", config)
        self.assertNotIn("no memory graph", config)

    def test_intake_classes_route_to_planning_entry_steps(self):
        """c3: for each shipped profile, every internal-intake out_by_class value
        that is not a closed-* terminal is an input queue of a planning process."""
        from sofa.planning import PLANNING_PROCESSES

        for name, project in (("mvp", "chufu"), ("sofa", "sofa")):
            with self.subTest(name=name):
                p, _ = load_profile(name=name)
                intake = next((proc for proc in p["processes"]
                               if proc["name"] == "internal-intake"), None)
                self.assertIsNotNone(intake, f"{project}: profile has no internal-intake process")
                entry = {proc["in"] for proc in p["processes"]
                         if proc["name"] in PLANNING_PROCESSES and isinstance(proc.get("in"), str)}
                self.assertTrue(entry, f"{project}: no planning entry queues")
                for work_class, queue in intake["out_by_class"].items():
                    if queue.startswith("closed-"):
                        continue
                    self.assertIn(queue, entry, f"{project}: internal-intake routes "
                                                f"{work_class!r} to {queue!r} with no "
                                                "planning entry step")

    def test_planning_entry_queues_ignore_list_valued_compute_producers(self):
        from sofa.profile import entry_queues

        processes = [{"name": "self-improvement", "in": []},
                     {"name": "internal-defect", "in": "internal-defects"}]
        self.assertEqual(entry_queues(processes, {"self-improvement", "internal-defect"}),
                         {"internal-defects"})

    def test_project_check_commands_copies_every_command_mapping(self):
        """The read path returns copies: neither the list nor the command
        mappings it holds alias the loaded profile."""
        p, _ = load_profile(name="sofa")
        commands, baseline = project_check_commands(p, "sofa")
        self.assertEqual(baseline, list(p["project_checks"]["sofa"]["baseline"]))
        expected = [dict(c) for c in p["project_checks"]["sofa"]["commands"]]
        commands[0]["cmd"] = "mutated"
        commands.clear()
        self.assertEqual(p["project_checks"]["sofa"]["commands"], expected)

    def test_resolve_check_plan_reads_the_same_validated_block(self):
        """The plan API and the copy API cannot drift: for each shipped profile
        the plan is exactly the validated commands in file order."""
        for name, project in (("sofa", "sofa"), ("mvp", "chufu")):
            with self.subTest(name=name):
                p, _ = load_profile(name=name)
                commands, _ = project_check_commands(p, project)
                self.assertEqual(resolve_check_plan(p),
                                 [(c["name"], c["cmd"], c["expect"]) for c in commands])

    def test_read_path_rejects_a_well_shaped_chufu_deviation(self):
        """`project_checks` enforces the reviewed Chufu command tuple for a
        caller-supplied profile too: one rule serves the load path and the read
        path, so `resolve_check_plan` cannot emit a plan that `validate_profile`
        would have rejected."""
        p, _ = load_profile(name="mvp")
        checks = p["project_checks"]["chufu"]
        commands = [
            {"name": "lint", "cmd": "python -m pytest", "expect": "exit 0"},
            {"name": "unit-tests", "cmd": "python -m pytest", "expect": "exit 0"},
            {"name": "types", "cmd": "python -m pytest", "expect": "exit 0"},
        ]
        self.assertNotEqual([(c["name"], c["cmd"], c["expect"]) for c in commands],
                            [CHECKS[0], APPLICATION, CHECKS[1]])
        checks["commands"] = commands
        checks["baseline"] = [c["name"] for c in commands]
        with self.assertRaises(ValueError):
            resolve_check_plan(p)
        with self.assertRaises(ValueError):
            project_check_commands(p, "chufu")

    def test_read_path_rejects_a_reordered_chufu_baseline(self):
        """The reviewed baseline order is part of the contract the read path
        enforces: a well-shaped `chufu` block whose baseline names are reordered
        is rejected by `resolve_check_plan`, not only by the load path. This pins
        the baseline half of the shared rule that
        test_read_path_rejects_a_well_shaped_chufu_deviation pins for `commands`.
        """
        p, _ = load_profile(name="mvp")
        checks = p["project_checks"]["chufu"]
        reordered = list(reversed(checks["baseline"]))
        self.assertNotEqual(reordered, checks["baseline"])
        p["project_checks"]["chufu"] = {**checks, "baseline": reordered}
        try:
            with self.assertRaises(ValueError):
                resolve_check_plan(p)
        finally:
            p["project_checks"]["chufu"] = checks

    def test_read_path_rejects_a_malformed_check_block(self):
        """A malformed check block fails the read path with the same
        `ValueError` the shape rule raises, not a `KeyError` from a lookup."""
        p, _ = load_profile(name="sofa")
        checks = p["project_checks"]["sofa"]
        for command in ({"cmd": "python -m pytest", "expect": "exit 0"}, "not-a-mapping"):
            with self.subTest(command=command):
                p["project_checks"]["sofa"] = {**checks, "commands": [command]}
                try:
                    with self.assertRaises(ValueError):
                        resolve_check_plan(p)
                finally:
                    p["project_checks"]["sofa"] = checks

    def test_read_path_rejects_non_string_baseline_name(self):
        """A baseline entry that is not a string fails the read path with the
        shape rule's `ValueError`, not a `TypeError` from the set subset test."""
        p, _ = load_profile(name="sofa")
        checks = p["project_checks"]["sofa"]
        p["project_checks"]["sofa"] = {**checks, "baseline": [["lint"]]}
        try:
            with self.assertRaises(ValueError):
                resolve_check_plan(p)
        finally:
            p["project_checks"]["sofa"] = checks

    def test_read_path_rejects_a_missing_check_block(self):
        """A profile without the project's check block fails the read path with
        this module's `ValueError`, not a `KeyError` escaping the lookup."""
        p, _ = load_profile(name="sofa")
        checks = p["project_checks"].pop("sofa")
        try:
            with self.assertRaises(ValueError):
                resolve_check_plan(p)
        finally:
            p["project_checks"]["sofa"] = checks

    def test_read_path_rejects_a_profile_without_a_project(self):
        """The `profile declares no project` require in `resolve_check_plan`
        fails with this module's `ValueError`, not a `KeyError` escaping the
        lookup, for a caller-supplied profile with no usable project name."""
        for profile in ({}, {"project": ""}, {"project": None}):
            with self.subTest(profile=profile):
                with self.assertRaisesRegex(ValueError, "profile declares no project"):
                    resolve_check_plan(profile)

    def test_read_path_reports_the_reviewed_chufu_contract_message(self):
        """The read path rejects a well-shaped `chufu` deviation with the reviewed
        contract message, not only with some `ValueError`: `require_check_block`
        runs the same `candidate command contract changed` require on the load and
        the read path, so no plan `validate_profile` would reject can be resolved."""
        p, _ = load_profile(name="mvp")
        checks = p["project_checks"]["chufu"]
        deviating = [{"name": c["name"], "cmd": "python -m pytest", "expect": c["expect"]}
                     for c in checks["commands"]]
        self.assertNotEqual(tuple((c["name"], c["cmd"], c["expect"]) for c in deviating),
                            (CHECKS[0], APPLICATION, CHECKS[1]))
        p["project_checks"]["chufu"] = {**checks, "commands": deviating}
        try:
            with self.assertRaisesRegex(ValueError, "candidate command contract changed"):
                resolve_check_plan(p)
        finally:
            p["project_checks"]["chufu"] = checks

    def test_project_checks_returns_a_copy_not_the_profile_block(self):
        """No caller can reach the loaded profile through `project_checks`: the
        returned block is a fresh `commands` list of fresh `dict`s and a fresh
        `baseline` list, so mutating it leaves the profile intact and every later
        read (`project_check_commands`, `resolve_check_plan`) sees the same
        validated values."""
        p, _ = load_profile(name="sofa")
        before = json.loads(json.dumps(p["project_checks"]["sofa"]))
        returned = project_checks(p, "sofa")
        returned["commands"][0]["cmd"] = "mutated"
        returned["baseline"].clear()
        self.assertEqual(p["project_checks"]["sofa"], before)

    def test_returned_baseline_list_does_not_alias_the_profile(self):
        """`project_check_commands` copies the baseline list too, so clearing the
        returned list cannot empty the profile's declared baseline."""
        p, _ = load_profile(name="sofa")
        _, baseline = project_check_commands(p, "sofa")
        baseline.clear()
        self.assertTrue(p["project_checks"]["sofa"]["baseline"])

    def test_project_check_commands_copies_at_element_level(self):
        """The ownership boundary sits on `project_check_commands` itself, not
        only on `project_checks`: the copy site is `check_block`, which
        `project_check_commands` calls directly, so mutating a returned command
        cannot reach the loaded profile. An earlier version stubbed
        `project_checks`; that stub was inert and is removed rather than
        relocated, because `project_check_commands` never calls it."""
        p, _ = load_profile(name="sofa")
        block = p["project_checks"]["sofa"]
        before = json.loads(json.dumps(block))
        commands, baseline = project_check_commands(p, "sofa")
        commands[0]["cmd"] = "mutated"
        commands.clear()
        baseline.clear()
        self.assertEqual(p["project_checks"]["sofa"], before)

    def test_read_path_rejects_a_profile_that_is_not_a_mapping(self):
        """`check_block` reports a profile that is not a mapping with this
        module's `ValueError`, not an `AttributeError` escaping the lookup. The
        `isinstance(p, dict)` guard at `check_block` gets its own guard case, so
        a refactor cannot turn the read-path error contract back into an
        attribute error."""
        for profile in (None, [], "profile"):
            with self.subTest(profile=profile):
                with self.assertRaisesRegex(ValueError, "missing sofa project checks"):
                    project_check_commands(profile, "sofa")

    ROTATION_PERSPECTIVES = (
        "review-journey-correctness",
        "review-journey-recovery",
        "review-privacy",
        "review-production-operations",
        "review-protocol-contract",
        "review-protocol-resilience",
        "review-security-access-control",
        "review-security-attack-surface",
        "review-security-memory-concurrency",
        "review-build-supply-chain",
        "review-release-recovery",
    )

    def test_sofa_review_skills_bind_the_25_rotation_perspectives(self):
        """c6: the Sofa profile's review_skills carries the 14 shipped names plus
        the 11 rotation perspectives, and every one of them resolves to exactly
        one config/skills/review/<name>/SKILL.md. `load_profile` raises unless
        every bound name resolves (src/sofa/profile.py:425-441), so reaching the
        subset assert proves the resolution must-hold; the resolved names are the
        exact keys the delivery perspectives map derives at src/sofa/runner.py:189
        (`for k in p["review_skills"]`). Red before the change: the 11 names are
        absent from review_skills. Guards dropping, mistyping or not appending a
        rotation name, and the verify-quality checklist / risk-effect
        perspectives subset rules staying resolvable over the extended set."""
        p, _ = load_profile(name="sofa")
        skills = set(p["review_skills"])
        missing = [name for name in self.ROTATION_PERSPECTIVES if name not in skills]
        self.assertEqual(
            missing, [],
            "review_skills must bind the rotation perspectives; missing: " + ", ".join(missing))
        self.assertEqual(len(p["review_skills"]), 25)
        self.assertEqual(sorted(p["review_skills"][:14]), sorted(
            ["review-behavior", "review-test-evidence", "review-readability",
             "review-error-handling", "review-component-design", "review-state-resources",
             "review-data-durability", "review-architecture", "review-api-contract",
             "review-api-consumer-fit", "review-documentation", "review-performance",
             "review-security-input-handling", "review-build-reproducibility"]))

    def test_validate_and_merge_conflict_route_pins_rework(self):
        """c8-guard: validate-and-merge declares `merge.conflict: rework` and
        the required-route check rejects a profile missing that route. Red
        until the profile gains the route and src/sofa/profile.py pins the
        ("validate-and-merge", "merge", "conflict", "rework") row; green
        after. Catches dropping the route, retargeting it away from rework,
        or dropping the required-route row so a missing route validates."""
        import yaml

        from sofa.profile import validate_profile

        voc = {}
        for name in ("estimate-bands", "risk", "severity", "priority"):
            doc = yaml.safe_load(
                (ROOT / "config" / "process" / f"{name}.yaml").read_text())
            voc[name] = doc["bands" if name == "estimate-bands" else "levels"]
        p, _ = load_profile(name="sofa")
        proc = next(
            proc for proc in p["processes"]
            if proc["name"] == "validate-and-merge")
        self.assertEqual(proc["routes"]["merge"].get("conflict"), "rework")
        del proc["routes"]["merge"]["conflict"]
        with self.assertRaises(ValueError):
            validate_profile(p, voc)

    def test_routed_outcomes_must_be_declared_signals(self):
        '''A route naming an outcome the step does not declare is rejected with
        a step- and outcome-named ValueError. The shipped profiles declare
        `merge` signals [pass, fail]; a `conflict` route on mvp is undeclared
        and must fail. Red before: validate_profile accepted it.'''
        voc = _vocabulary()
        p, _ = load_profile(name='mvp')
        proc = next(proc for proc in p['processes'] if proc['name'] == 'validate-and-merge')
        proc['routes']['merge']['conflict'] = 'rework'
        with self.assertRaisesRegex(
                ValueError,
                r'invalid merge\.conflict route: merge declares no conflict signal'):
            validate_profile(p, voc)

    def test_dict_signals_accept_declared_outcome_and_reject_unknown(self):
        '''verify-done declares a dict of signal groups; a routed outcome in
        any group's values is accepted, an undeclared one is rejected. The
        helper unions dict values, so the `integrity` group's `sensors-intact`
        is a declared outcome.'''
        voc = _vocabulary()
        p, _ = load_profile(name='sofa')
        proc = next(proc for proc in p['processes'] if proc['name'] == 'implement')
        proc['routes'] = {'verify-done': {'sensors-intact': 'rework'}}
        validate_profile(p, voc)
        proc['routes'] = {'verify-done': {'unknown-signal': 'rework'}}
        with self.assertRaisesRegex(
                ValueError,
                r'invalid verify-done\.unknown-signal route: verify-done declares no unknown-signal signal'):
            validate_profile(p, voc)

    def test_step_without_signals_stays_exempt(self):
        '''A step that declares no `signals` keeps accepting its routes.
        Adding an undeclared outcome still validates because there is no
        signal set to check against. Classification itself no longer routes
        clarification-needed to the human gate.'''
        voc = _vocabulary()
        p, _ = load_profile(name='mvp')
        proc = next(proc for proc in p['processes'] if proc['name'] == 'internal-defect')
        proc['routes']['classify'] = {'clarification-needed': 'human-gate',
                                      'unclassified': 'rework'}
        validate_profile(p, voc)

    def test_classification_clarification_no_longer_routes_to_the_human_gate(self):
        for name in ("sofa", "mvp"):
            with self.subTest(name=name):
                p, _ = load_profile(name=name)
                for process in p["processes"]:
                    for step in ("classify", "classify-indirect"):
                        route = (process.get("routes") or {}).get(step) or {}
                        self.assertNotIn("clarification-needed", route)

    def test_merge_fail_pin_wins_over_a_declared_signal(self):
        '''The pinned merge.fail route keeps its reviewed target. merge
        declares `fail`, so the signals check would accept any target; the pin
        still rejects human-gate with the existing message.'''
        voc = _vocabulary()
        p, _ = load_profile(name='sofa')
        proc = next(proc for proc in p['processes'] if proc['name'] == 'validate-and-merge')
        proc['routes']['merge']['fail'] = 'human-gate'
        with self.assertRaisesRegex(ValueError, r'invalid merge\.fail route: expected rework'):
            validate_profile(p, voc)

    def test_malformed_signals_shape_is_rejected(self):
        '''A bare string `signals` is a shape error naming the step, not a
        silent exemption: otherwise a routed undeclared outcome would pass.'''
        voc = _vocabulary()
        p, _ = load_profile(name='sofa')
        p['steps']['verify-done']['signals'] = 'sensors-intact'
        proc = next(proc for proc in p['processes'] if proc['name'] == 'implement')
        proc['routes'] = {'verify-done': {'unknown-signal': 'rework'}}
        with self.assertRaisesRegex(
                ValueError,
                r'invalid signals for verify-done: expected a list or a mapping of outcome lists'):
            validate_profile(p, voc)

    def test_dict_signal_group_that_is_not_a_list_is_a_shape_error(self):
        '''A mapping whose group value is a scalar is a shape error naming the
        step, not a misleading declares-no-X-signal message.'''
        voc = _vocabulary()
        p, _ = load_profile(name='sofa')
        p['steps']['verify-done']['signals'] = {'integrity': 'sensors-intact'}
        proc = next(proc for proc in p['processes'] if proc['name'] == 'implement')
        proc['routes'] = {'verify-done': {'unknown-signal': 'rework'}}
        with self.assertRaisesRegex(
                ValueError,
                r'invalid signals for verify-done: expected a list or a mapping of outcome lists'):
            validate_profile(p, voc)

    def test_unrouted_malformed_signals_shape_is_rejected(self):
        '''The shape check runs for every step, not only routed ones: a
        malformed declaration on a step no process routes still fails at load.'''
        voc = _vocabulary()
        p, _ = load_profile(name='sofa')
        p['steps']['merge-conflict']['signals'] = 'resolved'
        with self.assertRaisesRegex(
                ValueError,
                r'invalid signals for merge-conflict: expected a list or a mapping of outcome lists'):
            validate_profile(p, voc)

    def test_promoter_parks_an_unresolvable_conflict_itself(self):
        '''c8: the conflict disposition stays promoter-side. The done check
        greps src/sofa/promote.py for the unresolvable-conflict park site;
        this case makes that grep executable, so moving conflict handling out
        of the promoter (a new step or a profile-side route) fails here
        instead of leaving the mvp/sofa conflict disposition silently moved.
        Red-able only by editing promote.py, which is outside this task's edit
        set: its mutation exists for the proof and is reverted afterwards.'''
        needle = ('m["park_reason"] = ("unresolvable merge conflict with main '
                  'after %d round(s): %s"')
        source = (ROOT / "src" / "sofa" / "promote.py").read_text(encoding="utf-8")
        self.assertIn(needle, source)

    def test_sofa_profile_declares_self_improvement_truthfully(self):
        """c4-profile-graph: the self-improvement producer is truthful at
        load. scan-retrospectives keeps mechanism compute with a runnable
        command and its sensor contract (role sensor, requires
        step_run_traces, writes_to internal-issues); the process graph
        names both sensor steps, scan-retrospectives ->
        compare-actual-to-estimate; generate-retrospectives stays declared
        as a model step. Guards the wrong change of shipping a commandless
        or model-flipped compute step, keeping the stale
        generate-retrospectives graph, dropping compare-actual-to-estimate,
        or deleting the declared generate-retrospectives step."""
        p, _ = load_profile(name="sofa")
        step = p["steps"]["scan-retrospectives"]
        self.assertEqual(step["mechanism"], "compute")
        self.assertEqual(step["role"], "sensor")
        self.assertIn("step_run_traces", step["requires"])
        self.assertEqual(step["writes_to"], "internal-issues")
        command = step.get("command")
        self.assertIn(type(command), (str, list))
        self.assertTrue(command)
        tokens = command.split() if isinstance(command, str) else list(command)
        self.assertIn("sofa.self_improvement", tokens)
        self.assertIn("scan-retrospectives", tokens)
        proc = next(item for item in p["processes"]
                    if item["name"] == "self-improvement")
        self.assertEqual([s.strip() for s in proc["graph"].split("->")],
                         ["scan-retrospectives", "compare-actual-to-estimate"])
        self.assertEqual(p["steps"]["generate-retrospectives"]["mechanism"],
                         "model")

    def test_sofa_profile_self_improvement_config_is_truthful(self):
        """c7-config-truthful: the profile text matches the realised system.
        The grants block carries network deny and no credentials for
        scan-retrospectives and compare-actual-to-estimate; the absent
        block no longer names scan-retrospectives among the unimplemented
        compute steps, while the still-unimplemented scan-toolchain and
        gather-statistics keep their truthful claim. Guards the wrong
        change of dispatching a self-improvement compute step without a
        grants entry, keeping the stale unimplemented claim, or erasing the
        other producers' absence."""
        p, _ = load_profile(name="sofa")
        grants = p["grants"]
        self.assertEqual(grants["scan-retrospectives"],
                         {"network": "deny", "credentials": "none"})
        self.assertEqual(grants["compare-actual-to-estimate"],
                         {"network": "deny", "credentials": "none"})
        absent = "\n".join(p["absent"])
        self.assertNotIn("scan-retrospectives", absent)
        self.assertIn("scan-toolchain", absent)
        self.assertIn("gather-statistics", absent)


class ModelInventoryUrlGuardTests(unittest.TestCase):
    """c7 guards: the local /models URL guard inside `model_inventory`.

    The init cases mock `model_inventory` (tests/sofa/test_profile.py:53), so
    no existing case runs the real guard. Pinned contract from the done
    criteria: a bad base raises `ValueError` with the exact reviewed message;
    a good base fetches `base.rstrip('/') + '/models'` via `local_json` and
    returns the parsed id->row dict.
    """

    MESSAGE = ("use a local OpenAI-compatible HTTP URL with a port and /v1; "
               "no credentials in the URL")

    def test_bad_base_raises_with_the_reviewed_message(self):
        from sofa.project_config import model_inventory
        for base in ("https://127.0.0.1:4000/v1",
                     "http://127.0.0.1:4000/v1?x=1",
                     "http://127.0.0.1:4000/v1#frag",
                     "http://user:pw@127.0.0.1:4000/v1",
                     "http://example.com:4000/v1",
                     "http://127.0.0.1:4000/v2",
                     "http://127.0.0.1/v1",
                     "http://127.0.0.1:4000"):
            with self.subTest(base=base):
                with self.assertRaises(ValueError) as ctx:
                    model_inventory(base)
                self.assertEqual(str(ctx.exception), self.MESSAGE)

    def test_good_base_fetches_the_rstripped_v1_models_url(self):
        from unittest import mock
        from sofa.project_config import model_inventory
        for base in ("http://127.0.0.1:4000/v1", "http://127.0.0.1:4000/v1/"):
            with mock.patch("sofa.project_config.local_json",
                            return_value=({"data": [{"id": "m1"}]}, None)) as fetch:
                self.assertEqual(model_inventory(base), {"m1": {"id": "m1"}})
                self.assertEqual(fetch.call_args[0][0], "http://127.0.0.1:4000/v1/models")

    def test_model_inventory_rejects_non_list_data(self):
        """c1/c2: a 200 response whose `data` value is not a list still
        raises the reviewed `model server returned no data inventory`
        message. Runs the real `model_inventory`; only `local_json` is
        patched, so a weakened rows guard, a changed message or a
        renamed fetch call fails here."""
        from unittest import mock

        from sofa.project_config import model_inventory

        with mock.patch("sofa.project_config.local_json",
                        return_value=({"data": "oops"}, None)):
            with self.assertRaisesRegex(
                    ValueError, "model server returned no data inventory"):
                model_inventory("http://127.0.0.1:8080/v1")

    def test_model_inventory_rejects_other_missing_data_shapes(self):
        """c1/c2: the same reviewed message covers a `data` mapping, an absent
        `data` key and an explicit null; only `local_json` is patched, so a
        rows guard widened to accept any truthy value fails here while the
        neighbouring case still passes."""
        from unittest import mock

        from sofa.project_config import model_inventory

        for payload in ({"data": {"id": "m1"}}, {}, {"data": None}):
            with self.subTest(payload=payload):
                with mock.patch("sofa.project_config.local_json",
                                return_value=(payload, None)):
                    with self.assertRaisesRegex(
                            ValueError, "model server returned no data inventory"):
                        model_inventory("http://127.0.0.1:8080/v1")


class ModelInventoryWiringTests(unittest.TestCase):
    """The real `model_inventory` must drive `local_json`.

    Every init case mocks `model_inventory` wholesale, so no existing case
    reaches the wiring at src/sofa/project_config.py:271: the
    `_local_v1_models_url(base)` fetch and its (url, headers, None, 10)
    positional arguments. These cases patch only `local_json` (bound at
    src/sofa/project_config.py:13) and assert the full four-argument call
    tuple, so the named wrong changes fail instead of passing silently:
    an altered or dropped timeout, a discarded `headers` mapping and a base
    whose trailing slash is not stripped.
    """

    def test_model_inventory_passes_the_exact_local_json_tuple(self):
        """The real `model_inventory` drives `local_json` with exactly
        (url, {}, None, 10). Asserting the whole call object, not only
        `call_args[0][0]`, makes a narrowed or widened timeout and a dropped
        headers mapping fail here instead of passing silently."""
        from unittest import mock

        from sofa.project_config import model_inventory

        with mock.patch("sofa.project_config.local_json",
                        return_value=({"data": [{"id": "m"}]}, {})) as fetch:
            models = model_inventory("http://127.0.0.1:4123/v1")
        self.assertEqual(models, {"m": {"id": "m"}})
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(fetch.call_args,
                         mock.call("http://127.0.0.1:4123/v1/models", {}, None, 10))
        self.assertEqual(fetch.call_args[1], {})

    def test_trailing_slash_base_and_headers_reach_local_json_unharmed(self):
        """A base with a trailing slash reaches `local_json` as one
        single-slash `/v1/models` URL, and the caller's headers arrive as the
        second positional argument with the same timeout."""
        from unittest import mock

        from sofa.project_config import model_inventory

        with mock.patch("sofa.project_config.local_json",
                        return_value=({"data": [{"id": "m"}]}, {})) as fetch:
            model_inventory("http://127.0.0.1:4123/v1/",
                            headers={"Authorization": "Bearer x"})
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(
            fetch.call_args,
            mock.call("http://127.0.0.1:4123/v1/models",
                      {"Authorization": "Bearer x"}, None, 10))

    def test_plain_headers_are_forwarded_not_dropped(self):
        """A headers mapping without a bearer prefix is still forwarded
        unchanged; a `{}` that replaces `headers or {}` fails here."""
        from unittest import mock

        from sofa.project_config import model_inventory

        with mock.patch("sofa.project_config.local_json",
                        return_value=({"data": [{"id": "m"}]}, {})) as fetch:
            model_inventory("http://127.0.0.1:4123/v1",
                            headers={"Authorization": "x"})
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(
            fetch.call_args,
            mock.call("http://127.0.0.1:4123/v1/models", {"Authorization": "x"}, None, 10))

    def test_the_local_url_guard_runs_before_any_fetch(self):
        """The real `model_inventory` runs `_local_v1_models_url` first, so
        a refused base raises the reviewed ValueError text and `local_json` is
        never called."""
        from unittest import mock

        from sofa.project_config import model_inventory

        with mock.patch("sofa.project_config.local_json") as fetch:
            with self.assertRaises(ValueError) as ctx:
                model_inventory("http://example.com:4123/v1")
        self.assertEqual(str(ctx.exception),
                         "use a local OpenAI-compatible HTTP URL with a port and /v1; "
                         "no credentials in the URL")
        self.assertEqual(fetch.call_count, 0)


if __name__ == "__main__":

    unittest.main()
