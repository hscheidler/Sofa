import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from diwan import Refused
from sofa import candidate_checks, delivery as delivery_module
from sofa.candidate_checks import COMMANDS, REF
from sofa.delivery import Delivery


class _Connection:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.db.commit()
        return False


class _Ledger:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute(
            "CREATE TABLE deliveries(item TEXT PRIMARY KEY,base TEXT,head TEXT UNIQUE,"
            "repo TEXT,state TEXT,evidence TEXT)"
        )
        self.row = None

    def transaction(self):
        return _Connection(self.db)

    def get(self, run):
        assert run == "verify-run"
        return self.row


def _inventory_xml(path, names):
    cases = "".join("<TestCase><Name>%s</Name></TestCase>" % name for name in names)
    path.write_text("<Catch2TestRun>%s</Catch2TestRun>" % cases, encoding="utf8")


def _check_report(directory, revision, phase, names):
    directory.mkdir(parents=True)
    rows = []
    for name, command, _ in COMMANDS:
        row = {"name": name, "command": command, "revision": revision,
               "exit": 0, "diagnostics": []}
        if name == "unit-tests":
            row.update(counts={"total": len(names), "passed": len(names)},
                       inventory=len(names), inventory_exit=0, selection="unfiltered")
        if name == "build-chufu":
            row["application_linked"] = True
        rows.append(row)
    report = {"phase": phase, "revision": revision, "directory": str(directory),
              "checks": rows, "passed": True, "allow_crc_skip": False}
    _inventory_xml(directory / "unit-inventory.xml", names)
    (directory / "manifest.json").write_text(json.dumps(report), encoding="utf8")
    return report


def _candidate_checks_has_new_contract():
    base_definitions = {"git", "initialize", "workspace", "clean", "offline_catch",
                         "run_checks", "_run_checks", "file_hash", "checks_pass",
                         "inventory"}
    for name in dir(candidate_checks):
        if name.startswith("__") or name in base_definitions:
            continue
        value = getattr(candidate_checks, name)
        if (getattr(value, "__module__", None) == candidate_checks.__name__
                and (callable(value) or isinstance(value, type))):
            return True
    return False


class AcceptReplayDeterminismTests(unittest.TestCase):
    def test_identical_acceptance_replay_is_deterministic_and_keeps_one_record(self):
        base = "a" * 40
        head = "b" * 40
        item = "sofa-replay"
        names = ["test_alpha", "test_beta"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / "state"
            state.mkdir()
            tree = root / "tree"
            tree.mkdir()
            checks = root / "checks"
            baseline = _check_report(checks / "baseline", base, "check-build", names)
            precheck = _check_report(checks / "precheck", head, "check-build", names)
            merge_check = _check_report(checks / "merge", head, "merge", names)
            protected = {"tests/sofa/test_delivery_accept_replay.py": ["100644", "blob"]}
            verification = {
                "run": "verify-run",
                "integrity": "sensors-intact",
                "head": head,
                "criteria": [{"id": "c1", "verdict": "pass", "evidence": "ok"}],
            }
            task = {
                "id": item,
                "metadata": {"sofa": {
                    "done_criteria": [{
                        "id": "c1",
                        "kind": "executable",
                        "artifact": "src/sofa/delivery.py",
                        "check": "python -m unittest tests.sofa.test_delivery",
                        "expected": "candidate_checks structured evidence boundary",
                    }],
                    "delivery": {
                        "base": base,
                        "head": head,
                        "round": 0,
                        "proofs": [{"criterion": "c1"}],
                        "review": {"verdict": "LGTM", "head": head, "reports": {},
                                   "approval_required": False},
                        "verification": verification,
                        "criterion_records": {
                            "head": head,
                            "records": {"c1": {"status": "executed", "exit": 0}},
                        },
                        "protected": protected,
                        "perspectives": ["review-behavior"],
                        "precheck": precheck,
                        "merge_check": merge_check,
                        "baseline": baseline,
                    },
                }},
            }
            ledger = _Ledger()
            ledger.row = {
                "item": item,
                "step": "verify-done",
                "state": "done",
                "pin": json.dumps({"head": head, "round": 0, "perspective": None}),
                "output": json.dumps(verification),
            }

            def fake_git(_repo, *args):
                if args[:2] == ("rev-parse", REF):
                    return base
                if args[:1] == ("update-ref",):
                    return ""
                raise AssertionError("unexpected git call: %r" % (args,))

            instance = Delivery.__new__(Delivery)
            instance.state = state
            instance.ledger = ledger
            instance.store = None
            with mock.patch.object(delivery_module, "clean"), \
                    mock.patch.object(delivery_module, "files_at", return_value=protected), \
                    mock.patch.object(delivery_module, "criteria", return_value={"c1": {}}), \
                    mock.patch.object(delivery_module, "review_result",
                                       return_value=("LGTM", {})), \
                    mock.patch.object(delivery_module, "git", side_effect=fake_git):
                instance.accept(task, tree)
                instance.accept(task, tree)

            row = ledger.db.execute(
                "SELECT state FROM deliveries WHERE item=?", (item,)).fetchone()
            self.assertEqual(("accepted",), tuple(row))
            count = ledger.db.execute("SELECT COUNT(*) FROM deliveries").fetchone()[0]
            self.assertEqual(1, count)

            if _candidate_checks_has_new_contract():
                source = Path(delivery_module.__file__).read_text(encoding="utf8")
                for artifact in ("unit-inventory.xml", "manifest.json", "unit-tests.log"):
                    self.assertNotIn(
                        artifact, source,
                        "delivery still parses candidate_checks artifact: " + artifact)

    def test_failing_checks_with_missing_or_corrupt_manifest_is_controlled_refusal(self):
        base = "a" * 40
        head = "b" * 40
        item = "sofa-manifest-refusal"
        names = ["test_alpha"]
        for mode in ("missing", "corrupt"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                state = root / "state"
                state.mkdir()
                tree = root / "tree"
                tree.mkdir()
                checks = root / "checks"
                baseline = _check_report(checks / "baseline", base, "check-build", names)
                precheck = _check_report(checks / "precheck", head, "check-build", names)
                merge_check = _check_report(checks / "merge", head, "merge", names)
                precheck["revision"] = "c" * 40
                manifest = Path(precheck["directory"]) / "manifest.json"
                if mode == "missing":
                    manifest.unlink()
                else:
                    manifest.write_text("{", encoding="utf8")
                protected = {"tests/sofa/test_delivery_accept_replay.py": ["100644", "blob"]}
                verification = {
                    "run": "verify-run",
                    "integrity": "sensors-intact",
                    "head": head,
                    "criteria": [{"id": "c1", "verdict": "pass", "evidence": "ok"}],
                }
                task = {
                    "id": item,
                    "metadata": {"sofa": {
                        "done_criteria": [{
                            "id": "c1",
                            "kind": "executable",
                            "artifact": "src/sofa/delivery.py",
                            "check": "python -m unittest tests.sofa.test_delivery",
                            "expected": "candidate_checks structured evidence boundary",
                        }],
                        "delivery": {
                            "base": base,
                            "head": head,
                            "round": 0,
                            "proofs": [{"criterion": "c1"}],
                            "review": {"verdict": "LGTM", "head": head, "reports": {},
                                       "approval_required": False},
                            "verification": verification,
                            "criterion_records": {
                                "head": head,
                                "records": {"c1": {"status": "executed", "exit": 0}},
                            },
                            "protected": protected,
                            "perspectives": ["review-behavior"],
                            "precheck": precheck,
                            "merge_check": merge_check,
                            "baseline": baseline,
                        },
                    }},
                }
                ledger = _Ledger()
                ledger.row = {
                    "item": item,
                    "step": "verify-done",
                    "state": "done",
                    "pin": json.dumps({"head": head, "round": 0, "perspective": None}),
                    "output": json.dumps(verification),
                }
                instance = Delivery.__new__(Delivery)
                instance.state = state
                instance.ledger = ledger
                instance.store = None
                with mock.patch.object(delivery_module, "clean"):
                    with mock.patch.object(delivery_module, "files_at", return_value=protected):
                        with mock.patch.object(delivery_module, "criteria", return_value={"c1": {}}):
                            with mock.patch.object(delivery_module, "review_result",
                                                   return_value=("LGTM", {})):
                                with mock.patch.object(delivery_module, "git", return_value=base):
                                    with self.assertRaises(Refused) as caught:
                                        instance.accept(task, tree)
                self.assertIn("missing or stale runner check evidence", str(caught.exception))
