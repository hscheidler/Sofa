"""Regression sensors for criterion artifact pointers at protect-tests."""

import unittest
from unittest import mock

from sofa.delivery import source_bodies, touchpoint_path
from sofa.planning import criteria


class ArtifactPointerSensor(unittest.TestCase):
    """Pin artifact identity while Delivery._advance gains gap reporting."""

    @staticmethod
    def _defined(criterion_id, artifact):
        return criteria([{"id": criterion_id, "kind": "executable", "check": "check",
                          "expected": "expected", "artifact": artifact}])

    def test_missing_case_artifact_keeps_id_and_path(self):
        artifact = "tests/sofa/test_missing_case.py:MissingCase.test_case"
        defined = self._defined("B1-missing-case-flagged", artifact)
        self.assertIn("B1-missing-case-flagged", defined)
        self.assertEqual(touchpoint_path(defined["B1-missing-case-flagged"]["artifact"]),
                         "tests/sofa/test_missing_case.py")

    def test_present_case_artifact_source_stays_available(self):
        path = "tests/sofa/test_delivery.py"
        with mock.patch("sofa.delivery.files_at", return_value={path: ["100644", "blob"]}):
            with mock.patch("sofa.delivery.blob_text", return_value="sensor") as blob:
                bodies = source_bodies("/tree", "head", [path, "tests/sofa/test_absent.py"])
        self.assertEqual(bodies, {path: "sensor"})
        blob.assert_called_once_with("/tree", "blob")

    def test_non_path_artifact_prose_is_ignored(self):
        prose = "Delivery._advance criterion handling remains unchanged"
        with mock.patch("sofa.delivery.files_at", return_value={}):
            with mock.patch("sofa.delivery.blob_text") as blob:
                bodies = source_bodies("/tree", "head", [prose])
        self.assertEqual(bodies, {})
        blob.assert_not_called()

    def test_original_reproduction_pointer_keeps_id_and_path(self):
        path = "tests/sofa/test_c1_artifact_pointer.py"
        defined = self._defined("R1-original-reproduction-sensor", path)
        self.assertIn("R1-original-reproduction-sensor", defined)
        self.assertEqual(touchpoint_path(defined["R1-original-reproduction-sensor"]["artifact"]), path)
