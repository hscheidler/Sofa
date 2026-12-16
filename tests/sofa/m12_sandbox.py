"""Host launcher: stage only the runner, synthetic bindings and tests in the running devcontainer."""

import io
import json
import subprocess
import tempfile
import unittest
import zipfile

from sofa.profile import ROOT
from sofa.runner import freeze
from sofa.sandbox import Sandbox
from test_preflight import bindings

# Every helper a delivery pattern imports is staged with it. The fixture runs inside
# the sandbox from the archive alone, so a helper left out of the staging set is a
# collection error there, not a host import that still resolves.
DELIVERY_HELPERS = {"delivery_conformance.py", "planning_conformance.py",
                    "store_conformance.py", "test_runner.py"}


def sandbox_case(pattern, *, planning=False, delivery=False):
    box = Sandbox(ROOT.parent / "b-tree")
    settings = bindings()
    settings["budget_classes"] = {name: {"tokens": 200000, "usd": .15}
                                  for name in settings["budget_classes"]}
    for variants in settings["copilot_variants"].values():
        for r in variants:
            r.update(input_usd_per_token=.0000001, output_usd_per_token=.0000002, max_output_tokens=1024)
    if delivery:
        if pattern in ("recovery_conformance.py", "experiment_conformance.py"):
            settings["host_limits"]["workspace_bytes"] = 128 * 1024 * 1024
        from sofa.delivery import freeze_delivery
        bundle = freeze_delivery(settings, box.capacity(), owner="operator", local_models=["independent-fixture"])
        if pattern == "experiment_conformance.py":
            from sofa.decisions import freeze_planner
            bundle = dict(delivery=bundle, planner=freeze_planner(settings, box.capacity(), owner="operator"),
                          limits={k: settings[k] for k in ("soft_limit_usd", "hard_limit_usd", "host_limits")})
    elif planning:
        from sofa.decisions import freeze_planner
        bundle = freeze_planner(settings, box.capacity(), owner="operator")
    else:
        bundle = freeze(settings, box.capacity())
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        for file in [*(ROOT / "sofa").glob("*.py"),
                     *(ROOT / "tests" / name for name in {"store_conformance.py", "test_runner.py", pattern}
                       | (DELIVERY_HELPERS if delivery else set()))]:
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
    rc = subprocess.call([sys.executable,'-m','unittest','discover','-s','tests','-p',sys.argv[1],'-v'], cwd=src)
    if not rc and sys.argv[1] in ('delivery_conformance.py', 'recovery_conformance.py', 'experiment_conformance.py'):
        with open(os.path.join(src, sys.argv[1].split('_')[0] + '-evidence.json')) as f:
            print('DRILL_EVIDENCE=' + f.read())
        # The review-resume drill writes review evidence beside the delivery evidence; forward it so a
        # killed-and-resumed review leaves a record the host keeps, not one that dies with the sandbox.
        review = os.path.join(src, 'review-evidence.json')
        # delivery_conformance.py must always leave a review record behind; a silent skip would
        # let the record-retention guarantee regress without any signal.
        if sys.argv[1] == 'delivery_conformance.py' and not os.path.exists(review):
            sys.exit('review-evidence.json missing for ' + sys.argv[1])
        if os.path.exists(review):
            with open(review) as f:
                print('REVIEW_EVIDENCE=' + f.read())
    sys.exit(rc)
"""
    command = box.command("unshare", "-Urn", "python3", "-c", stage, pattern)
    command.insert(2, "-i")  # docker exec must attach stdin for the staged archive.
    proc = subprocess.run(command, input=archive.getvalue(), check=True, stdout=subprocess.PIPE if delivery else None)
    if delivery:
        evidence, = [json.loads(line.removeprefix(b"DRILL_EVIDENCE=")) for line in proc.stdout.splitlines()
                     if line.startswith(b"DRILL_EVIDENCE=")]
        output = ROOT / ".sofa-runs"
        output.mkdir(exist_ok=True)
        prefix = {"experiment_conformance.py": "m16-fixture-", "recovery_conformance.py": "m15-recovery-",
                  "delivery_conformance.py": "m14-fixture-"}[pattern]
        with tempfile.NamedTemporaryFile(mode="w", prefix=prefix, suffix=".json", dir=output,
                                         delete=False, encoding="utf8") as f:
            json.dump(evidence, f, indent=2)
            print("Compiled fixture evidence:", f.name)
        reviews = [json.loads(line.removeprefix(b"REVIEW_EVIDENCE=")) for line in proc.stdout.splitlines()
                   if line.startswith(b"REVIEW_EVIDENCE=")]
        if pattern == "delivery_conformance.py" and not reviews:
            raise SystemExit("no REVIEW_EVIDENCE forwarded for " + pattern)
        if reviews:
            with tempfile.NamedTemporaryFile(mode="w", prefix="review-" + prefix, suffix=".json", dir=output,
                                             delete=False, encoding="utf8") as f:
                json.dump(reviews[0], f, indent=2)
                print("Review-resume fixture evidence:", f.name)


class M12Sandbox(unittest.TestCase):
    def test_one_step(self):
        sandbox_case("step_conformance.py")
