import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa.sandbox import InsideChufu, Sandbox


def layout(checkout="/srv/proj"):
    return {
        "checkout": checkout,
        "devtools": {"destination": "/opt/tools", "volume": "proj-tools"},
        "tools": "/opt/tools",
        "model_base": "http://host.docker.internal:8080/v1",
    }


def docker(checkout="/srv/proj", destination="/opt/tools", volume="proj-tools"):
    def check_output(command, **kwargs):
        if command[:2] == ["docker", "ps"]:
            return "container\t" + os.path.normcase(str(Path(checkout).resolve())) + "\n"
        return json.dumps([{"Destination": destination, "Name": volume}])
    return check_output


class SandboxLayoutTests(unittest.TestCase):
    def test_layout_drives_checkout_workdir_path_and_mount(self):
        with patch("subprocess.check_output", side_effect=docker()):
            box = Sandbox("/srv/proj", layout())
        self.assertEqual(box.checkout, "/srv/proj")
        command = box.command("git", "status")
        self.assertEqual(command[command.index("--workdir") + 1], "/srv/proj")
        self.assertIn("/opt/tools/bin", command[-1])
        self.assertNotIn("$HOME/devtools/bin", command[-1])

    def test_mount_check_uses_configured_destination_and_volume(self):
        with patch("subprocess.check_output", side_effect=docker(destination="/mnt/other")):
            with self.assertRaisesRegex(ValueError, "/opt/tools"):
                Sandbox("/srv/proj", layout())
        with patch("subprocess.check_output", side_effect=docker(volume="other-tools")):
            with self.assertRaisesRegex(ValueError, "proj-tools"):
                Sandbox("/srv/proj", layout())

    def test_defaults_stay_byte_identical_without_layout(self):
        with patch("subprocess.check_output", side_effect=docker(
                checkout="/workspaces/b-tree", destination="/home/vscode/devtools",
                volume="b-tree-devtools")):
            box = Sandbox("/workspaces/b-tree")
        self.assertEqual(box.checkout, "/workspaces/b-tree")
        self.assertEqual(
            box.command("true")[-1],
            'export PATH="$HOME/.opencode/bin:$HOME/devtools/bin:$PATH"; exec true')
        for broken, pattern in (
                (docker(checkout="/workspaces/b-tree", destination="/mnt/other",
                        volume="b-tree-devtools"), "/home/vscode/devtools"),
                (docker(checkout="/workspaces/b-tree", destination="/home/vscode/devtools",
                        volume="other-tools"), "b-tree-devtools")):
            with self.subTest(pattern=pattern), patch(
                    "subprocess.check_output", side_effect=broken), self.assertRaisesRegex(
                    ValueError, pattern):
                Sandbox("/workspaces/b-tree")

    def test_default_sandbox_keeps_revision_and_capacity(self):
        for name in ("read", "revision", "capacity"):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(Sandbox, name, None)))
        with patch("subprocess.check_output", side_effect=docker(
                checkout="/workspaces/b-tree", destination="/home/vscode/devtools",
                volume="b-tree-devtools")):
            box = Sandbox("/workspaces/b-tree")

        def run(command, **kwargs):
            return (b"deadbeef\n" if "rev-parse" in " ".join(command)
                    else b'{"cpu": 2, "memory": 3, "disk": 4}')

        with patch("subprocess.check_output", side_effect=run):
            self.assertEqual(box.revision("HEAD"), "deadbeef")
            self.assertEqual(box.capacity(), {"cpu": 2, "memory": 3, "disk": 4})


class InsideChufuLayoutTests(unittest.TestCase):
    def test_configured_checkout_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, "is_file", return_value=True):
            resolved = str(Path(tmp).resolve())
            box = InsideChufu(tmp, layout(resolved))
            self.assertEqual(box.checkout, resolved)

    def test_mismatch_names_configured_and_actual(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, "is_file", return_value=True):
            actual = str(Path(tmp).resolve())
            with self.assertRaises(ValueError) as caught:
                InsideChufu(tmp, layout("/srv/proj"))
        message = str(caught.exception)
        self.assertIn("/srv/proj", message)
        self.assertIn(actual, message)

    def test_without_layout_the_b_tree_checkout_is_required(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, "is_file", return_value=True):
            actual = str(Path(tmp).resolve())
            with self.assertRaises(ValueError) as caught:
                InsideChufu(tmp)
        message = str(caught.exception)
        self.assertIn("/workspaces/b-tree", message)
        self.assertIn(actual, message)
