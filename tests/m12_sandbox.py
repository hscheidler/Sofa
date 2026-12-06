"""Host launcher: stage only the runner, synthetic bindings and tests in the running devcontainer."""

import io
import json
import subprocess
import unittest
import zipfile

from sofa.profile import ROOT
from sofa.runner import freeze
from sofa.sandbox import Sandbox
from test_preflight import bindings


def sandbox_case(pattern, *, planning=False):
    box = Sandbox(ROOT.parent / "b-tree")
    settings = bindings()
    settings["budget_classes"] = {name: {"tokens": 200000, "usd": .15}
                                  for name in settings["budget_classes"]}
    for variants in settings["copilot_variants"].values():
        for r in variants:
            r.update(input_usd_per_token=.0000001, output_usd_per_token=.0000002, max_output_tokens=1024)
    if planning:
        from sofa.decisions import freeze_planner
        bundle = freeze_planner(settings, box.capacity(), owner="operator")
    else:
        bundle = freeze(settings, box.capacity())
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        for file in [*(ROOT / "sofa").glob("*.py"),
                     *(ROOT / "tests" / name for name in ("beads_conformance.py", "test_runner.py", pattern))]:
            z.write(file, file.relative_to(ROOT).as_posix())
        z.writestr("fixture.json", json.dumps(bundle))
    stage = """
import fcntl, io, os, socket, struct, subprocess, sys, tempfile, zipfile
if socket.if_nameindex() != [(1, 'lo')]:
    raise RuntimeError('M1.2 fixture requires a private loopback-only network namespace')
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    fcntl.ioctl(sock, 0x8914, struct.pack('16sh', b'lo', 0x49))
with tempfile.TemporaryDirectory(prefix='sofa-m12-code-') as src:
    zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())).extractall(src)
    os.environ['PATH'] = os.path.expanduser(
        '~/.local/share/sofa/tools/beads-1.3.4-dolt-2.8.0/bin:') + os.environ['PATH']
    sys.exit(subprocess.call([sys.executable,'-m','unittest','discover','-s','tests',
                              '-p',sys.argv[1],'-v'], cwd=src))
"""
    command = box.command("unshare", "-Urn", "python3", "-c", stage, pattern)
    command.insert(2, "-i")  # docker exec must attach stdin for the staged archive.
    subprocess.run(command, input=archive.getvalue(), check=True)


class M12Sandbox(unittest.TestCase):
    def test_one_step(self):
        sandbox_case("step_conformance.py")
