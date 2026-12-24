import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from sofa import preflight, project_config, report
from sofa.baseline import run_baseline
from sofa.operator import blockers
from sofa.profile import ROOT, classification_label, load_profile, load_yaml


def bindings():
    return {
        "soft_limit_usd": 1, "hard_limit_usd": 2,
        "budget_classes": {k: {"tokens": 10, "usd": 0.01} for k in ("minimal", "standard", "generous")},
        "copilot_variants": {tier: [
            dict(provider="copilot", model=f"fixture-{tier}", version="test", options={"effort": i},
                 input_usd_per_token=0.01, output_usd_per_token=0.02, max_output_tokens=10)
            for i in (1, 2)] for tier in ("cheap", "medium", "expensive")},
        "strata_model": "fixture", "gate_timeout": "1d", "recent_closed_window": "7d",
        "stall_timeout": "2m", "step_timeout": "5m", "diagnostic_task_limit": 1,
        "host_limits": dict(cpu=1, memory_bytes=100, min_free_memory_bytes=20,
                            workspace_bytes=200, min_free_disk_bytes=30),
        "recovery_limits": dict(log_bytes=10, artifact_bytes=20, backup_bytes=30, log_retention="1d",
                                artifact_retention="2d", backup_interval="1h", backup_window="2h",
                                restore_target="15m", backup_destination="s3://fixture-bucket/backups"),
    }


class ConfigTests(unittest.TestCase):
    def test_registered_models_must_be_distinct_installed_openrouter_aliases(self):
        from sofa.project_config import project_models
        free = "subquadratic/subq-savant-1.5"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo/".sofa").mkdir()
            config = {"planner": "local", "providers": {"openrouter": [free]}}
            (repo/".sofa/models.json").write_text(json.dumps(config))
            self.assertEqual(project_models(repo, "models.json"), config)
            for invalid in ([free, free], ["not-registered:free"], {"api_key": "invalid"}):
                with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "distinct aliases"):
                    project_models(repo, {**config, "providers": {"openrouter": invalid}})
            paid = "deepseek/deepseek-v4.1-flash-1214"
            for selection in ([paid], [free, free], ["not-registered:free"]):
                with self.subTest(selection=selection), self.assertRaisesRegex(ValueError, "classifier"):
                    project_models(repo, {**config, "providers": {"openrouter": [free, paid]},
                                          "classifiers": selection})

    def test_verifier_must_be_a_registered_distinct_openrouter_alias(self):
        from sofa.project_config import project_models
        paid = "deepseek/deepseek-v4.1-flash-1214"
        verifier = "subquadratic/subq-savant-1.5"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo/".sofa").mkdir()
            base = {"planner": paid, "verifier": verifier, "providers": {"openrouter": [paid, verifier]}}
            self.assertEqual(project_models(repo, base), base)
            for invalid in ({**base, "verifier": paid},               # the same model as the planner
                            {**base, "verifier": "strata"},           # a catalog alias, but not OpenRouter
                            {**base, "verifier": "not-registered:free"},
                            {"planner": paid, "verifier": verifier}):  # no registered providers
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    project_models(repo, invalid)

    def test_sortable_priority_uses_native_rank_not_translated_text(self):
        profile, _ = load_profile()
        labels = [classification_label(profile, "priority", key, text) for key, text in
                  (("backlog", "AAA"), ("unknown", "BBB"), ("high", "ZZZ"), ("normal", "YYY"))]
        self.assertEqual(sorted(labels), ["1-ZZZ", "2-YYY", "4-AAA", "8-BBB"])
        with self.assertRaises(KeyError):
            classification_label(profile, "priority", "not-applicable", "N/A")

    def test_missing_bindings_and_unsafe_values(self):
        from sofa.operator import layout
        p, _ = load_profile()
        capacity = {"cpu": 2, "memory": 120, "disk": 230}
        self.assertEqual(blockers(p, bindings(), capacity), [])
        self.assertIn("missing operator.copilot_variants", blockers(p, {}, capacity))
        config = bindings()
        del config["copilot_variants"]["cheap"][0]["output_usd_per_token"]
        config["copilot_variants"]["expensive"][1] = config["copilot_variants"]["medium"][0]
        config["host_limits"]["memory_bytes"] += 1
        config["recovery_limits"]["backup_window"] = "59m"
        reasons = "\n".join(blockers(p, config, capacity))
        for reason in ("output_usd_per_token", "duplicate identity", "exceeds", "backup_window"):
            self.assertIn(reason, reasons)

        defaults = {
            "checkout": "/workspaces/b-tree",
            "devtools": {"destination": "/home/vscode/devtools", "volume": "b-tree-devtools"},
            "tools": "/home/vscode/devtools",
            "model_base": "http://host.docker.internal:8080/v1",
        }
        self.assertEqual(layout(bindings()), defaults)
        self.assertEqual(blockers(p, {**bindings(), "layout": defaults}, capacity), [])
        for key, value in (
            ("checkout", "relative"),
            ("tools", "relative"),
            ("model_base", "https://host.docker.internal:8080/v1"),
        ):
            unsafe = {**bindings(), "layout": {**defaults, key: value}}
            with self.subTest(key=key):
                self.assertIn("operator.layout." + key, "\n".join(blockers(p, unsafe, capacity)))
        unsafe = {**bindings(), "layout": {
            **defaults, "devtools": {**defaults["devtools"], "volume": ""}}}
        self.assertIn("operator.layout.devtools.volume", "\n".join(blockers(p, unsafe, capacity)))
        omitted = {**bindings(), "layout": {**defaults}}
        del omitted["layout"]["tools"]
        self.assertIn("operator.layout.tools", "\n".join(blockers(p, omitted, capacity)))

    def test_project_retention_is_optional_and_validated(self):
        p, _ = load_profile()
        capacity = {"cpu": 2, "memory": 120, "disk": 230}
        base = bindings()
        self.assertEqual(blockers(p, base, capacity), [])
        self.assertEqual(blockers(p, {**base, "project_retention": None}, capacity), [])
        disabled = {"enabled": False, "keep_count": None, "max_age": None}
        self.assertEqual(blockers(p, {**base, "project_retention": disabled}, capacity), [])
        self.assertEqual(blockers(p, {**base, "project_retention": {
            "enabled": True, "keep_count": 3, "max_age": "30d"}}, capacity), [])
        self.assertEqual(blockers(p, {**base, "project_retention": {"enabled": True}}, capacity), [])
        self.assertEqual(blockers(p, {**base, "project_retention": {
            "enabled": None, "keep_count": None, "max_age": None}}, capacity), [])
        for bad, expected in (
            ({"enabled": True, "keep_count": -1}, "invalid operator.project_retention.keep_count"),
            ({"enabled": True, "max_age": "5y"}, "invalid operator.project_retention.max_age"),
            ({"enabled": "yes", "keep_count": 3}, "invalid operator.project_retention.enabled"),
            ({"enabled": False, "unexpected": None}, "invalid operator.project_retention.unexpected"),
            ({"enabled": False, "keep_count": 1},
             "invalid operator.project_retention: disabled retention must not set keep_count or max_age"),
            ({"enabled": False, "max_age": "30d"},
             "invalid operator.project_retention: disabled retention must not set keep_count or max_age"),
        ):
            with self.subTest(bad=bad):
                reasons = "\n".join(blockers(p, {**base, "project_retention": bad}, capacity))
                self.assertIn(expected, reasons)
        for bad in (5, "yes", [30, "d"]):
            with self.subTest(bad=bad):
                reasons = "\n".join(blockers(p, {**base, "project_retention": bad}, capacity))
                self.assertEqual(reasons, "invalid operator.project_retention")
        referencing = json.loads(json.dumps(p))
        referencing["fixture"] = {"retention": "operator.project_retention"}
        self.assertNotIn("invalid profile binding: operator.project_retention",
                         "\n".join(blockers(referencing, base, capacity)))
        self.assertNotIn("invalid profile binding: operator.project_retention",
                         "\n".join(blockers(referencing, {**base, "project_retention": None}, capacity)))

    def test_broken_graph_effect_and_skill_block_static_validation(self):
        from sofa.profile import validate_profile
        voc = {}
        for name in ("estimate-bands", "severity", "priority", "risk"):
            v = load_yaml((ROOT / "config" / "process" / (name + ".yaml")).read_bytes())
            voc[name] = v.get("levels", v.get("bands"))
        profile, _ = load_profile()
        profile["queues"].append({"name": "unused"})
        with self.assertRaisesRegex(ValueError, "no consumer: unused"):
            validate_profile(profile, voc)
        profile["queues"].pop()
        voc["risk"][0]["effect"]["unbound"] = True
        with self.assertRaisesRegex(ValueError, "vocabulary effect unbound"):
            validate_profile(profile, voc)
        del voc["risk"][0]["effect"]["unbound"]
        profile["processes"][-1]["routes"]["merge"]["fail"] = "closed-successful"
        with self.assertRaisesRegex(ValueError, "merge.fail route"):
            validate_profile(profile, voc)
        with patch.object(Path, "is_file", autospec=True, side_effect=lambda f: (
                f.parent.name != "review-api-contract" and f.exists())):
            with self.assertRaisesRegex(ValueError, "unresolved or ambiguous skill: review-api-contract"):
                load_profile()


    def test_intake_classes_must_have_an_entry_step(self):
        from sofa.planning import PLANNING_PROCESSES
        from sofa.profile import entry_queues, validate_profile

        def loaded():
            voc = {}
            for name in ("estimate-bands", "severity", "priority", "risk"):
                v = load_yaml((ROOT / "config" / "process" / (name + ".yaml")).read_bytes())
                voc[name] = v.get("levels", v.get("bands"))
            profile, _ = load_profile()
            intake, = [p for p in profile["processes"] if p["name"] == "internal-intake"]
            return profile, voc, intake

        # A declared queue that no planning process enters has no entry step.
        profile, voc, intake = loaded()
        entry = entry_queues(profile["processes"], PLANNING_PROCESSES)
        spare = next(q["name"] for q in profile["queues"] if q["name"] not in entry)
        intake["out_by_class"]["operations"] = spare
        with self.assertRaisesRegex(ValueError, "internal-intake routes work class 'operations' to "
                                                + repr(spare) + " with no planning entry step"):
            validate_profile(profile, voc)

        # A queue reached only later in the graph is not direct membership.
        profile, voc, intake = loaded()
        intake["out_by_class"]["other"] = spare
        with self.assertRaisesRegex(ValueError, "internal-intake routes work class 'other' to " + repr(spare)):
            validate_profile(profile, voc)

        # An entry queue of a planning process is accepted.
        profile, voc, intake = loaded()
        intake["out_by_class"]["other"] = sorted(entry)[0]
        validate_profile(profile, voc)

        # Terminals are not entry steps and are not required to be.
        for terminal in ("closed-with-reason", "closed-successful"):
            with self.subTest(terminal=terminal):
                profile, voc, intake = loaded()
                intake["out_by_class"]["other"] = terminal
                validate_profile(profile, voc)

    def test_inside_chufu_raises_when_dockerenv_file_is_missing(self):
        """Characterization guard for the dockerenv disjunct in InsideChufu.

        With no /.dockerenv file present the matching checkout path must
        still be rejected, so removing the dockerenv disjunct at
        sofa/sandbox.py:52 or rewriting the message fails here. The check is
        written against the raise, not against any internals.
        """
        from sofa.sandbox import InsideChufu

        sentinel = {"/.dockerenv": True}

        def present(path, *args):
            # Report every path present except the devcontainer sentinel, so the
            # sentinel disjunct is the only branch that can raise here. Under a
            # blanket return_value=False a checkout check going through a Path
            # predicate would raise for a second reason and the case would pass
            # even with the sentinel disjunct removed; keying the answer on the
            # path keeps this assertion a live sensor for that disjunct.
            return sentinel.get(str(path), True)

        # Neutralise the checkout disjunct on every predicate the probe could
        # use, not only Path.is_file. Otherwise the checkout probe could reach
        # the real filesystem, raise on its own, and leave the case green with
        # the sentinel disjunct at sofa/sandbox.py:52 removed; with all three
        # predicates patched the sentinel is the only reason left to raise.
        with contextlib.ExitStack() as stack:
            for name in ("is_file", "is_dir", "exists"):
                stack.enter_context(patch.object(
                    Path, name, autospec=True, side_effect=present))
            # Differential control, executed in the same patched environment: with
            # the sentinel reported present the matching checkout must be
            # accepted, so the raise in the negative case cannot come from the
            # checkout disjunct. If this construction raises instead, the checkout
            # disjunct does not go through a patched Path predicate and the
            # negative case would be green even with the sentinel disjunct removed
            # -- fail here rather than carry an inert sensor.
            try:
                InsideChufu("/workspaces/b-tree")
            except ValueError as error:
                self.fail("checkout probe ignored the patched Path predicates, so this case "
                          "cannot isolate the /.dockerenv disjunct: " + str(error))
            sentinel["/.dockerenv"] = False
            with self.assertRaisesRegex(
                    ValueError,
                    "expected the Chufu devcontainer and /workspaces/b-tree checkout"):
                InsideChufu("/workspaces/b-tree")


class ConfigRegistryDerivationTests(unittest.TestCase):
    """C5 regression guards (task sofa-c854cb5975f9c4c7272d4fc4ec0717e7).

    Provider and kind come from the registry model entry, never from the
    openai//openrouter/ route prefix, so a two-provider registry is expressed
    by the entries themselves and a recorded-provider fallback keeps unknown
    aliases intact.
    """

    ROWS = [
        {"model_name": "alpha",
         "litellm_params": {"model": "openrouter/lab/alpha",
                            "input_cost_per_token": 5.0e-8,
                            "output_cost_per_token": 3.0e-7},
         "provider": "openrouter", "kind": "hosted"},
        {"model_name": "beta",
         "litellm_params": {"model": "vertex/beta",
                            "input_cost_per_token": 1.0e-8,
                            "output_cost_per_token": 2.0e-7},
         "provider": "vertex", "kind": "hosted"},
        {"model_name": "strata",
         "litellm_params": {"model": "openai/strata-local"},
         "provider": "strata", "kind": "local"},
    ]

    def setUp(self):
        patcher = patch.object(project_config, "gateway_rows", return_value=self.ROWS)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_registry_provider_kind_overrides_model_prefix(self):
        self.assertEqual(project_config.gateway_providers(),
                         {"openrouter": ["alpha"], "vertex": ["beta"], "strata": ["strata-local"]})
        self.assertEqual(project_config.local_models(), {"strata"})
        # Only the OpenRouter-billed entry is priced: `beta` is a vertex route, and `sofa init`
        # refuses an implementer or verifier absent from this map, so the map stays OpenRouter-only.
        self.assertEqual(project_config.openrouter_rates(), {"alpha": (5.0e-8, 3.0e-7)})

    def test_report_keeps_provider_for_unknown_registry_member(self):
        providers = report._upstream_providers()
        self.assertEqual(providers.get("alpha"), "openrouter")
        self.assertEqual(providers.get("beta"), "vertex")
        self.assertEqual(providers.get("strata"), "strata")

    def test_an_openrouter_entry_without_cost_fields_is_not_priced(self):
        # The priced-only arm: an OpenRouter-billed free-tier route must not reserve at (0.0, 0.0).
        rows = self.ROWS + [{"model_name": "free-x",
                             "litellm_params": {"model": "openrouter/lab/free-x"}}]
        with patch.object(project_config, "gateway_rows", return_value=rows):
            self.assertEqual(project_config.openrouter_rates(), {"alpha": (5.0e-8, 3.0e-7)})

    def test_report_keeps_recorded_provider_for_a_member_without_a_provider(self):
        rows = self.ROWS + [{"model_name": "broken", "litellm_params": {}}]
        with patch.object(project_config, "gateway_rows", return_value=rows):
            self.assertNotIn("broken", report._upstream_providers())

    def test_gateway_providers_distinguishes_colliding_leaves(self):
        rows = [{"model_name": "a1", "litellm_params": {"model": "openrouter/lab/alpha"}},
                {"model_name": "a2", "litellm_params": {"model": "openrouter/z-ai/alpha"}}]
        with patch.object(project_config, "gateway_rows", return_value=rows):
            names = project_config.gateway_providers()["openrouter"]
        self.assertEqual(len(names), 2)
        self.assertEqual(len(set(names)), 2)

    def test_gateway_providers_collision_names_are_order_independent(self):
        # A namespaced route and a single-segment route share the leaf `beta` under one provider. Reading
        # the rows one at a time let the second row's routed path equal the leaf already stored, so both
        # orders must be decided from the whole provider: `beta` and `vertex/beta`, never twice `beta`.
        namespaced = {"model_name": "n1", "litellm_params": {"model": "vertex/beta"},
                      "provider": "vertex", "kind": "hosted"}
        single = {"model_name": "s1", "litellm_params": {"model": "beta"},
                  "provider": "vertex", "kind": "hosted"}
        for rows in ([namespaced, single], [single, namespaced]):
            with self.subTest(rows=[r["model_name"] for r in rows]):
                with patch.object(project_config, "gateway_rows", return_value=rows):
                    names = project_config.gateway_providers()["vertex"]
                self.assertEqual(sorted(names), ["beta", "vertex/beta"])

    def test_two_aliases_on_one_routed_model_stay_distinct_in_either_order(self):
        # The routed path is identical here, so only the catalog alias still tells the two deployments
        # apart; every occurrence is renamed together, so the answer never depends on row order.
        first = {"model_name": "a1", "litellm_params": {"model": "openrouter/lab/alpha"}}
        second = {"model_name": "a2", "litellm_params": {"model": "openrouter/lab/alpha"}}
        for rows in ([first, second], [second, first]):
            with self.subTest(rows=[r["model_name"] for r in rows]):
                with patch.object(project_config, "gateway_rows", return_value=rows):
                    names = project_config.gateway_providers()["openrouter"]
                self.assertEqual(sorted(names), ["a1", "a2"])

    def test_a_namespaced_zero_price_free_deployment_is_allowed(self):
        rows = [{"model_name": "alpha:free",
                 "litellm_params": {"model": "openrouter/lab/alpha:free",
                                    "extra_body": {"provider": {
                                        "allow_fallbacks": False,
                                        "max_price": {"prompt": 0, "completion": 0}}}},
                 "model_info": {"id": "alpha-free-id"}}]
        value = {"planner": "alpha", "providers": {"openrouter": ["alpha:free"]},
                 "classifiers": ["alpha:free"]}
        with patch.object(project_config, "gateway_rows", return_value=rows):
            self.assertEqual(project_config.classifier_deployments(value),
                             {"alpha:free": "alpha-free-id"})

    def test_a_zero_price_route_billed_by_another_provider_is_not_a_classifier(self):
        # The registry entry decides, not the `openrouter/` route: an entry that names another provider is
        # not an OpenRouter deployment, so the identical zero-price shape is refused. Pinned opposite of
        # `test_a_namespaced_zero_price_free_deployment_is_allowed`, so a revert to the route-prefix match
        # fails one of the two.
        rows = [{"model_name": "alpha:free",
                 "litellm_params": {"model": "openrouter/lab/alpha:free",
                                    "extra_body": {"provider": {
                                        "allow_fallbacks": False,
                                        "max_price": {"prompt": 0, "completion": 0}}}},
                 "provider": "vertex", "kind": "hosted",
                 "model_info": {"id": "alpha-free-id"}}]
        value = {"planner": "alpha", "providers": {"openrouter": ["alpha:free"]},
                 "classifiers": ["alpha:free"]}
        with patch.object(project_config, "gateway_rows", return_value=rows):
            with self.assertRaisesRegex(ValueError, "zero-price OpenRouter deployment"):
                project_config.classifier_deployments(value)


class PoolBlockValidationTests(unittest.TestCase):
    """C5 regression guards for the optional `pools` block of project_models.

    Every branch is executed here: the block is accepted with the verifier inside
    pools.verification, and refused when a pool name is unknown, when the block is
    declared but empty, when the block is not a mapping, when a pool's members are
    not a non-empty list of strings, when a pool repeats an alias or names an
    unregistered one, when the verifier sits outside pools.verification, and when the
    verifier doubles as an implementation model. A declared-but-null verifier is
    refused by file name. A second hosted provider is accepted, so the removed
    openrouter-only refusal stays removed.
    """

    ROWS = ConfigRegistryDerivationTests.ROWS
    MODELS_FILE = r"config/models/models\.yaml"

    def setUp(self):
        patcher = patch.object(project_config, "gateway_rows", return_value=self.ROWS)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_pools_block_is_accepted_when_the_verifier_is_in_the_verification_pool(self):
        value = {"planner": "alpha", "verifier": "beta",
                 "pools": {"implementation": ["alpha"], "verification": ["beta", "strata"]}}
        self.assertIs(project_config.project_models(None, value), value)

    def test_a_second_hosted_provider_is_accepted(self):
        value = {"planner": "alpha", "providers": {"vertex": ["beta"]}}
        self.assertIs(project_config.project_models(None, value), value)

    def test_unknown_pool_name_is_refused_by_name(self):
        value = {"planner": "alpha", "pools": {"implementaton": ["alpha"]}}
        with self.assertRaisesRegex(ValueError,
                                    "unknown model pool implementaton.*" + self.MODELS_FILE):
            project_config.project_models(None, value)

    def test_a_declared_but_empty_pools_block_is_refused(self):
        value = {"planner": "alpha", "pools": {}}
        with self.assertRaisesRegex(ValueError, "at least one pool.*" + self.MODELS_FILE):
            project_config.project_models(None, value)

    def test_a_pool_must_list_distinct_registered_aliases(self):
        for members in (["alpha", "alpha"], ["not-registered"]):
            with self.subTest(members=members):
                value = {"planner": "alpha", "pools": {"implementation": members}}
                with self.assertRaisesRegex(ValueError, "distinct registered gateway aliases"):
                    project_config.project_models(None, value)

    def test_the_verifier_must_be_a_member_of_the_verification_pool(self):
        value = {"planner": "alpha", "verifier": "beta",
                 "pools": {"implementation": ["alpha"], "verification": ["strata"]}}
        with self.assertRaisesRegex(ValueError, "member of pools.verification"):
            project_config.project_models(None, value)

    def test_the_verifier_may_not_be_an_implementation_model(self):
        value = {"planner": "strata", "verifier": "alpha",
                 "pools": {"implementation": ["alpha"], "verification": ["alpha"]}}
        with self.assertRaisesRegex(ValueError, "may not be an implementation model"):
            project_config.project_models(None, value)

    def test_a_declared_but_null_verifier_is_refused_naming_the_file(self):
        # Base refused it; a value-less `verifier:` must not silently drop independent verification.
        with self.assertRaisesRegex(ValueError, self.MODELS_FILE):
            project_config.project_models(None, {"planner": "alpha", "verifier": None})

    def test_a_non_mapping_pools_block_is_refused(self):
        for pools in ("implementation", ["implementation"], 3):
            with self.subTest(pools=pools):
                with self.assertRaisesRegex(ValueError,
                                            "expected named model pools.*" + self.MODELS_FILE):
                    project_config.project_models(None, {"planner": "alpha", "pools": pools})

    def test_a_pool_members_value_must_be_a_nonempty_string_list(self):
        for members in ([], "alpha", ["alpha", 3], {"alpha": True}):
            with self.subTest(members=members):
                value = {"planner": "alpha", "pools": {"implementation": members}}
                with self.assertRaisesRegex(ValueError, "distinct registered gateway aliases"):
                    project_config.project_models(None, value)


class PreviewTests(unittest.TestCase):
    def test_two_previews_only_read_snapshot_and_capacity(self):
        data = (b"# Backlog\n## Design\n- New allocator\n  - bound RAM\n"
                b"  ```\n# not a heading\n  ```\n## Findings\n- Wrong key\nSuggested fix: codec.\n"
                b"- Extract helper\n## Not Tasks\n- Not an action\n")
        sandbox = Mock(spec_set=["id", "revision", "read", "capacity"])
        sandbox.id = "test"
        sandbox.revision.return_value = "abc"
        sandbox.capacity.return_value = {"cpu": 2, "memory": 1000, "disk": 1000}
        sandbox.read.side_effect = lambda *a: {("git", "show", "abc:TODO.md"): data}[a]
        outputs = []
        with patch.object(preflight, "Sandbox", return_value=sandbox), patch.object(
            sys, "argv", ["preflight", "preview", "--line", "4", "--line", "9", "--line", "11"]
        ), patch("subprocess.Popen", side_effect=AssertionError("preview launched a process")), patch(
            "socket.socket.connect", side_effect=AssertionError("preview contacted a service")
        ):
            for _ in range(2):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(preflight.main(), 0)
                outputs.append(json.loads(out.getvalue()))
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual([c[0] for c in sandbox.method_calls], ["revision", "read", "capacity"] * 2)
        entries = outputs[0]["entries"]
        self.assertEqual(len(entries), 3)
        self.assertIn("# not a heading", entries[0]["proposed"]["description"])
        self.assertEqual(entries[1]["source"]["heading"], ["Backlog", "Findings"])
        self.assertIn("Suggested fix: codec.", entries[1]["proposed"]["description"])
        self.assertTrue(all(e["work_class"] == "unclassified" and
                            e["proposed"]["labels"] == ["sofa:q-internal-issues"] for e in entries))


class BaselineTests(unittest.TestCase):
    def run_case(self, directory, summary, configure_exit=0, sanitizer=False):
        box = Mock()
        commands = []

        def read(*args, **kwargs):
            if args[0] == "mktemp":
                return b"/private/fixture\n"
            if args[:2] == ("git", "rev-parse"):
                return b"fixture\n"
            if args[0] == "find" and sanitizer:
                return b"./build/ASAN_output.42\0"
            if args[0] == "cat":
                return b"ERROR: AddressSanitizer"
            if "--list-tests" in args:
                return b"<MatchingTests>" + b"<TestCase/>" * 8 + b"</MatchingTests>"
            return b""

        def run(command, stdout, stderr):
            cmd = tuple(command[command.index("10") + 1:])
            commands.append(" ".join(cmd))
            if cmd[0] == "./b.sh":
                stdout.write(summary)
            return subprocess.CompletedProcess(command, configure_exit if cmd[0] == "./c.sh" else 0)

        box.read.side_effect = read
        box.command.side_effect = lambda *args, **kwargs: list(args)
        with patch("subprocess.run", side_effect=run):
            report = run_baseline(box, directory, {"base_revision": "fixture"}, b"# todo\n")
        self.assertEqual(report, json.loads((directory / "manifest.json").read_text()))
        self.assertEqual((directory / "TODO.md").read_bytes(), b"# todo\n")
        self.assertEqual(report["accepted_merges"], 0)
        self.assertIn("worktree", box.read.call_args.args)
        return report, commands

    def test_only_complete_clean_checks_pass(self):
        cases = (
            (b"All tests passed (24 assertions in 8 test cases)\n", False, "passed"),
            (b"test cases: 8 | 7 passed | 1 skipped\n", False, "blocked"),
            (b"test started but never finished\n", False, "blocked"),
            (b"All tests passed (24 assertions in 3 test cases)\n", False, "blocked"),
            (b"x.cpp:3:4: warning: diagnostic\nAll tests passed (24 assertions in 8 test cases)\n",
             False, "blocked"),
            (b"All tests passed (24 assertions in 8 test cases)\n", True, "blocked"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            for i, (text, sanitizer, expected) in enumerate(cases):
                with self.subTest(text=text, sanitizer=sanitizer):
                    report, commands = self.run_case(Path(tmp) / str(i), text, sanitizer=sanitizer)
                    self.assertEqual(commands, ["./c.sh -c -d -s -a", "./b.sh -a -u"])
                    self.assertEqual(report["baseline"], expected)
            report, commands = self.run_case(Path(tmp) / "red", b"", configure_exit=2)
            self.assertEqual(commands, ["./c.sh -c -d -s -a"])
            self.assertEqual(report["checks"][-1]["status"], "not-run")
            self.assertEqual(report["baseline"], "blocked")


class CheckoutDefaultTests(unittest.TestCase):
    """The resolved layout, not a literal, decides the checkout and box defaults."""

    def run_preflight(self, argv, constructor_name):
        sandbox = Mock(spec_set=["id", "revision", "read", "capacity"])
        sandbox.id = "test"
        sandbox.revision.return_value = "abc"
        sandbox.capacity.return_value = {"cpu": 2, "memory": 1000, "disk": 1000}
        sandbox.read.return_value = b"# TODO\n"
        constructor = Mock(return_value=sandbox)
        with patch.object(preflight, constructor_name, constructor), patch.object(
                sys, "argv", ["preflight", *argv]), contextlib.redirect_stdout(io.StringIO()):
            preflight.main()
        return constructor

    def write_operator(self, directory, settings):
        operator = Path(directory) / "operator.yaml"
        operator.write_text(json.dumps(settings))
        return operator

    def test_outside_container_default_checkout_stays_beside_the_sofa_root(self):
        constructor = self.run_preflight(["validate"], "Sandbox")
        constructor.assert_called_once_with(ROOT.parent / "b-tree", None)

    def test_outside_container_ignores_the_layout_checkout_but_still_passes_the_layout(self):
        resolved = {
            "checkout": "/srv/proj",
            "devtools": {"destination": "/opt/tools", "volume": "proj-tools"},
            "tools": "/opt/tools",
            "model_base": "http://host.docker.internal:8080/v1",
        }
        with tempfile.TemporaryDirectory() as tmp:
            operator = self.write_operator(tmp, {"layout": resolved})
            with patch.object(preflight, "layout", return_value=resolved):
                constructor = self.run_preflight(
                    ["validate", "--operator", str(operator)], "Sandbox")
        constructor.assert_called_once_with(ROOT.parent / "b-tree", resolved)

    def test_inside_container_default_checkout_without_operator_is_b_tree(self):
        constructor = self.run_preflight(["validate", "--inside-container"], "InsideChufu")
        constructor.assert_called_once_with(Path("/workspaces/b-tree"), None)

    def test_inside_container_default_checkout_follows_the_operator_layout(self):
        resolved = {
            "checkout": "/srv/proj",
            "devtools": {"destination": "/opt/tools", "volume": "proj-tools"},
            "tools": "/opt/tools",
            "model_base": "http://host.docker.internal:8080/v1",
        }
        with tempfile.TemporaryDirectory() as tmp:
            operator = self.write_operator(tmp, {"layout": resolved})
            with patch.object(preflight, "layout", return_value=resolved):
                constructor = self.run_preflight(
                    ["validate", "--inside-container", "--operator", str(operator)],
                    "InsideChufu")
        checkout, _ = constructor.call_args.args
        self.assertEqual(checkout, Path("/srv/proj"))

    def test_the_box_receives_the_resolved_operator_layout(self):
        resolved = {
            "checkout": "/srv/proj",
            "devtools": {"destination": "/opt/tools", "volume": "proj-tools"},
            "tools": "/opt/tools",
            "model_base": "http://host.docker.internal:8080/v1",
        }
        with tempfile.TemporaryDirectory() as tmp:
            operator = self.write_operator(tmp, {"layout": resolved})
            with patch.object(preflight, "layout", return_value=resolved):
                constructor = self.run_preflight(
                    ["validate", "--inside-container", "--operator", str(operator)],
                    "InsideChufu")
        self.assertIs(constructor.call_args.args[1], resolved)
