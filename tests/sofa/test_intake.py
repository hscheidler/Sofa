import contextlib
import io
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from sofa.storage import StoreError
from sofa.intake import import_records, proposals


class IntakeTests(unittest.TestCase):
    def test_line_shifts_preserve_ids_and_shared_context(self):
        source = (b"# TODO\n## Storage\nMeasure recovery first.\n- Fix metadata\n  - nested constraint\n"
                  b"Suggested fix: use a codec.\n- [x] Done\n## Other\n- Fix metadata\n"
                  b"## Not Tasks\n- Decided already\n")
        before = proposals(source, "first")
        after = proposals(b"\n" + source, "second")
        self.assertEqual(len(before), 2)
        self.assertNotEqual(before[0]["id"], before[1]["id"])
        self.assertEqual([r["id"] for r in before], [r["id"] for r in after])
        self.assertEqual(before[0]["description"], "- Fix metadata\n  - nested constraint\nSuggested fix: use a codec.")
        self.assertEqual(before[0]["metadata"]["sofa"]["source"]["context"], ["Measure recovery first."])
        self.assertEqual(proposals(source, "first", [6, 4]), [before[0]])

    def test_ambiguous_entry_identity_is_not_silently_collapsed(self):
        with self.assertRaisesRegex(ValueError, "ambiguous TODO identity"):
            proposals(b"# Work\n- Same\n- Same\n  - different context\n", "abc")

    def test_conflicting_replay_never_adopts_unrelated_or_changed_content(self):
        from unittest.mock import Mock
        store = Mock()
        old, = proposals(b"# Tasks\n- Same title\n  - old context\n", "old")
        new, = proposals(b"# Tasks\n- Same title\n  - new context\n", "new")
        store.list.return_value = [old]
        with self.assertRaisesRegex(ValueError, "reconcile"):
            list(import_records(store, [new]))

    def test_a_fresh_external_ref_is_created(self):
        from unittest.mock import Mock
        store = Mock()
        store.list.return_value = []
        store.create.side_effect = lambda **kw: {**kw, "id": "sofa-new"}
        new, = proposals(b"# Tasks\n- Fresh title\n", "rev")
        self.assertEqual([row["outcome"] for row in import_records(store, [new])], ["created"])

    def test_checkout_is_explicit_and_never_a_hardcoded_default(self):
        import contextlib
        import io
        import sys
        from pathlib import Path
        from unittest.mock import patch

        from sofa import intake

        module = Path(intake.__file__).read_text(encoding="utf-8")
        self.assertNotIn("/workspaces/b-tree", module)
        self.assertIn("--checkout", module)

        stderr = io.StringIO()
        argv = ["intake", "--workspace", "store", "--endpoint", "http://issues",
                "--token-file", "token", "--all"]
        with patch.object(sys, "argv", argv), contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as raised:
                intake.main()
        self.assertNotEqual(raised.exception.code, 0)
        self.assertIn("--checkout", stderr.getvalue())
        # parser.error prints the usage line (which itself lists [--checkout CHECKOUT])
        # before the message, so pin the error line: a reworded failure that no longer
        # names --checkout must redden C11 instead of hiding behind the usage text.
        error_lines = [line for line in stderr.getvalue().splitlines() if "error:" in line]
        self.assertTrue(error_lines, stderr.getvalue())
        self.assertIn("--checkout is required", "\n".join(error_lines))


class CheckoutValidationGuards(unittest.TestCase):
    """Guards for sofa-312d26ee97578b3393ab8e0fa046e0ae (define-done criteria
    C1, C2, C3, C6): main() must refuse a bad --checkout, naming `--checkout`
    and the offending path, before any git subprocess runs; the read-only
    `git rev-parse --is-inside-work-tree` probe is the only git call that
    validation may make. Each case runs the real entry point with
    subprocess.check_output stubbed, so reaching check_output fails the test
    by itself. The cases are red until the validation exists; the
    implementing step must turn them green and may not edit them.
    """

    def setUp(self):
        self.scratch = Path(tempfile.mkdtemp(prefix="intake-guard-"))
        self.addCleanup(shutil.rmtree, self.scratch, True)

    def run_main(self, *argv):
        """Run sofa.intake's __main__ block with patched argv. Returns
        (exit_code, delivered, run_calls); delivered joins the SystemExit
        text (the `intake blocked:` channel) with argparse `error:` lines,
        so a refusal hidden behind the usage line cannot pass."""
        stderr = io.StringIO()
        real_run = subprocess.run
        run_calls = []

        def spy(*args, **kwargs):
            run_calls.append(args[0] if args else kwargs.get("args"))
            return real_run(*args, **kwargs)

        with patch.object(sys, "argv", ["intake", *argv]), \
                contextlib.redirect_stderr(stderr), \
                patch.object(subprocess, "check_output", Mock(side_effect=AssertionError(
                    "subprocess.check_output ran before --checkout was validated"))), \
                patch.object(subprocess, "run", spy):
            try:
                runpy.run_module("sofa.intake", run_name="__main__")
            except SystemExit as exc:
                code = exc.code
            else:
                code = 0
        text = code if isinstance(code, str) else ""
        text += "\n" + "\n".join(
            line for line in stderr.getvalue().splitlines() if "error:" in line)
        return code, text, run_calls

    def test_c1_missing_checkout_path_is_refused_before_any_git_call(self):
        missing = self.scratch / "no-such-checkout"
        code, text, run_calls = self.run_main(
            "--checkout", str(missing), "--workspace", "store",
            "--endpoint", "http://issues", "--token-file", "token", "--all")
        self.assertNotEqual(code, 0, text)
        self.assertIn("--checkout", text)
        self.assertIn(str(missing), text)
        self.assertEqual(run_calls, [])

    def test_c2_regular_file_checkout_is_refused_before_any_git_call(self):
        plain = self.scratch / "plain.txt"
        plain.write_text("not a directory")
        code, text, run_calls = self.run_main(
            "--checkout", str(plain), "--workspace", "store",
            "--endpoint", "http://issues", "--token-file", "token", "--all")
        self.assertNotEqual(code, 0, text)
        self.assertIn("--checkout", text)
        self.assertIn(str(plain), text)
        self.assertEqual(run_calls, [])

    def test_c3_non_git_directory_is_probed_then_refused_naming_flag(self):
        code, text, run_calls = self.run_main(
            "--checkout", str(self.scratch), "--workspace", "store",
            "--endpoint", "http://issues", "--token-file", "token", "--all")
        self.assertNotEqual(code, 0, text)
        self.assertIn("--checkout", text)
        self.assertIn(str(self.scratch), text)
        self.assertNotIn("CalledProcessError", text)
        self.assertEqual(len(run_calls), 1, run_calls)
        probe = run_calls[0]
        self.assertIn("rev-parse", probe)
        self.assertIn("--is-inside-work-tree", probe)
        self.assertIn(str(self.scratch), probe)
        self.assertNotIn("--verify", probe)

    def test_c6_late_calledprocesserror_reproduction_is_gone(self):
        missing = self.scratch / "nonexistent-checkout-xyz"
        code, text, run_calls = self.run_main(
            "--checkout", str(missing), "--workspace", "store",
            "--endpoint", "http://issues", "--token-file", "token", "--all")
        self.assertNotEqual(code, 0, text)
        self.assertIn("--checkout", text)
        self.assertIn(str(missing), text)
        self.assertNotIn("CalledProcessError", text)
        self.assertEqual(run_calls, [])


class CheckoutCauseAndProbeEnvironmentTests(unittest.TestCase):
    """Guards for the two review findings on sofa-312d26ee97578b3393ab8e0fa046e0ae:
    a broken symlink is named as such instead of being reported absent (68adbbfe),
    and the probe keeps the caller's discovery-shaping variables so the probe and
    the real git calls cannot disagree about --checkout (591d456c). New tests only;
    the CheckoutValidationGuards cases above stay byte-identical.
    """

    def refuse(self, checkout):
        """Run the real entry point for one --checkout and return the delivered refusal text."""
        stderr = io.StringIO()
        argv = ["intake", "--checkout", str(checkout), "--workspace", "store",
                "--endpoint", "http://issues", "--token-file", "token", "--all"]
        with patch.object(sys, "argv", argv), \
                contextlib.redirect_stderr(stderr), \
                patch.object(subprocess, "check_output", Mock(side_effect=AssertionError(
                    "subprocess.check_output ran before --checkout was validated"))):
            try:
                runpy.run_module("sofa.intake", run_name="__main__")
            except SystemExit as exc:
                code = exc.code
            else:
                code = 0
        text = code if isinstance(code, str) else ""
        return text + "\n" + "\n".join(
            line for line in stderr.getvalue().splitlines() if "error:" in line)

    def test_a_broken_symlink_names_the_symlink_not_a_missing_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "checkout-link"
            link.symlink_to(Path(tmp) / "gone")
            text = self.refuse(link)
        self.assertIn("--checkout", text)
        self.assertIn(str(link), text)
        self.assertIn("broken symlink", text)
        self.assertNotIn("does not exist", text)

    def test_the_probe_keeps_discovery_shaping_variables_and_drops_redirection(self):
        from sofa.intake import probe_environment

        env = {"PATH": "/bin", "GIT_DIR": "/elsewhere", "GIT_WORK_TREE": "/elsewhere",
               "GIT_CEILING_DIRECTORIES": "/ceiling", "GIT_DISCOVERY_ACROSS_FILESYSTEM": "1"}
        self.assertEqual(probe_environment(env),
                         {"PATH": "/bin", "GIT_CEILING_DIRECTORIES": "/ceiling",
                          "GIT_DISCOVERY_ACROSS_FILESYSTEM": "1"})
        self.assertEqual(probe_environment({}), {})

    def test_an_unreadable_checkout_names_the_access_failure(self):
        """A stat() that fails with a non-FileNotFoundError OSError is named as an access
        failure, not as a missing path, and still before any git call."""
        with tempfile.TemporaryDirectory() as tmp:
            blocked = Path(tmp) / "blocked-checkout"
            blocked.mkdir()
            real_stat = Path.stat

            def denied(path, *args, **kwargs):
                if path == blocked:
                    raise PermissionError(13, "Permission denied")
                return real_stat(path, *args, **kwargs)

            stderr = io.StringIO()
            argv = ["intake", "--checkout", str(blocked), "--workspace", "store",
                    "--endpoint", "http://issues", "--token-file", "token", "--all"]
            with patch.object(sys, "argv", argv), contextlib.redirect_stderr(stderr), \
                    patch.object(Path, "stat", denied), \
                    patch.object(subprocess, "check_output", Mock(side_effect=AssertionError(
                        "subprocess.check_output ran before --checkout was validated"))):
                try:
                    runpy.run_module("sofa.intake", run_name="__main__")
                except SystemExit as exc:
                    code = exc.code
                else:
                    code = 0
        text = code if isinstance(code, str) else ""
        text += "\n" + stderr.getvalue()
        self.assertNotEqual(code, 0, text)
        self.assertIn("--checkout", text)
        self.assertIn(str(blocked), text)
        self.assertIn("cannot be accessed", text)

    def test_a_probe_that_cannot_launch_names_the_flag_and_the_path(self):
        """When git cannot be launched for the probe, the refusal names --checkout, the path
        and that cause, and no check_output call is made."""
        with tempfile.TemporaryDirectory() as tmp:
            checkout = Path(tmp) / "checkout"
            checkout.mkdir()
            stderr = io.StringIO()
            argv = ["intake", "--checkout", str(checkout), "--workspace", "store",
                    "--endpoint", "http://issues", "--token-file", "token", "--all"]
            with patch.object(sys, "argv", argv), contextlib.redirect_stderr(stderr), \
                    patch.object(subprocess, "check_output", Mock(side_effect=AssertionError(
                        "subprocess.check_output ran before --checkout was validated"))), \
                    patch.object(subprocess, "run", Mock(side_effect=OSError("no git"))):
                try:
                    runpy.run_module("sofa.intake", run_name="__main__")
                except SystemExit as exc:
                    code = exc.code
                else:
                    code = 0
        text = code if isinstance(code, str) else ""
        text += "\n" + stderr.getvalue()
        self.assertNotEqual(code, 0, text)
        self.assertIn("--checkout", text)
        self.assertIn(str(checkout), text)
        self.assertIn("could not be probed", text)

