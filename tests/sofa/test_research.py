"""The cross-attempt research digest: a research step killed at its deadline leaves its inspection evidence for
the next attempt of the same step, so the work is not repeated from scratch."""

import json
import tempfile
import unittest
from pathlib import Path

from sofa.research import research_carry


def _event(kind, **fields):
    return json.dumps({"event": kind, **fields})


def _tool_call(call_id, command):
    return _event("provider.response", body={"choices": [{"message": {"tool_calls": [
        {"id": call_id, "function": {"name": "inspect_source", "arguments": json.dumps({"command": command})}}]}}]})


class ResearchCarryTests(unittest.TestCase):
    def _log(self, *lines):
        handle = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
        self.addCleanup(Path(handle.name).unlink, missing_ok=True)
        handle.write("\n".join(lines) + "\n")
        handle.close()
        return handle.name

    def test_it_records_each_command_and_its_output_in_order(self):
        path = self._log(
            _tool_call("a", "git log"), _event("tool.result", tool_call_id="a", body={"output": "abc\n def"}),
            _tool_call("b", "grep x"), _event("tool.result", tool_call_id="b", body={"output": "x:1"}))
        out = research_carry(path)
        self.assertIn("`git log` -> abc def", out)   # whitespace collapses to one line
        self.assertIn("`grep x` -> x:1", out)

    def test_a_log_with_no_tool_results_yields_nothing(self):
        self.assertEqual(research_carry(self._log(_event("provider.request", body={}))), "")

    def test_it_keeps_the_newest_evidence_when_over_the_limit(self):
        lines = [_event("tool.result", tool_call_id=str(i), body={"output": "o" * 200}) for i in range(20)]
        out = research_carry(self._log(*lines), limit=300)
        self.assertLessEqual(len(out), 300)
        self.assertTrue(out)                          # the digest is nonempty, not a sliced-away stub


class RememberResearchTests(unittest.TestCase):
    class _Store:
        def __init__(self, item):
            self.item = item

        def issue(self, iid):
            return self.item

        def update(self, iid, *, metadata=None, **kwargs):
            self.item["metadata"] = metadata

    def test_it_persists_the_digest_on_the_item(self):
        from sofa.runner import _remember_research
        handle = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
        self.addCleanup(Path(handle.name).unlink, missing_ok=True)
        handle.write("\n".join([_tool_call("a", "git log"),
                                _event("tool.result", tool_call_id="a", body={"output": "HEAD"})]) + "\n")
        handle.close()
        store = self._Store({"id": "sofa-x", "metadata": {"sofa": {"next_step": "classify"}}})
        _remember_research(store, "sofa-x", handle.name)
        self.assertIn("`git log` -> HEAD", store.item["metadata"]["sofa"]["research_carry"])
        # A log with no evidence leaves the item untouched rather than writing an empty carry.
        empty = self._Store({"id": "sofa-x", "metadata": {"sofa": {}}})
        _remember_research(empty, "sofa-x", handle.name.replace(".jsonl", "-missing.jsonl"))
        self.assertEqual(empty.item["metadata"]["sofa"], {})


if __name__ == "__main__":
    unittest.main()
