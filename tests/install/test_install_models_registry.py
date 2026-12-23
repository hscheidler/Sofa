"""Installing the model-pool registry when the source tree carries it.

The registry is optional for older synthetic source trees, but a real checkout ships
config/models/models.yaml and runtime readers resolve it from the installed share path.
"""
import tempfile
import unittest
from pathlib import Path

from tests.install.test_install import _source, _write, installer


class ModelsRegistryInstallTests(unittest.TestCase):
    def test_install_copies_models_yaml_when_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _source(root)
            _write(src / "config" / "models" / "models.yaml", b"schema_version: 1\nmodels: {}\n")
            prefix = root / "prefix"
            installer.install(src, prefix)
            dest = prefix / "share" / "sofa" / "config" / "models" / "models.yaml"
            self.assertEqual(dest.read_bytes(), b"schema_version: 1\nmodels: {}\n")

    def test_install_allows_a_source_without_models_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _source(root)
            prefix = root / "prefix"
            installer.install(src, prefix)
            self.assertFalse((prefix / "share" / "sofa" / "config" / "models" / "models.yaml").exists())


if __name__ == "__main__":
    unittest.main()
