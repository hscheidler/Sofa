"""Isolated provider-text guard for criterion C3-tool-text-truthful."""

import unittest

from sofa.research import READ_ISSUE, SEARCH


class ToolTextTruthIsolatedGuardTests(unittest.TestCase):
    """Pin only the provider-visible contract, without gateway or runner imports."""

    def test_provider_text_and_schema_name_returned_fields_and_exclusive_selector(self):
        description = SEARCH["function"]["description"]
        self.assertIn(
            "Every match carries its id, title, description cut at 800 characters, path, labels, "
            "status, closed_at, type and links; labels and links are cut at 20 entries",
            description,
        )
        self.assertIn("{matches, total, truncated, window_seconds}", description)

        params = READ_ISSUE["function"]["parameters"]
        self.assertEqual(params["required"], ["then_answer"])
        self.assertEqual(params.get("oneOf"), [{"required": ["id"]}, {"required": ["step_log"]}])
        self.assertEqual(set(params["properties"]), {"id", "step_log", "then_answer"})
        self.assertIs(params["additionalProperties"], False)


        if __name__ == "__main__":
            unittest.main()
