"""Opt-in real Chufu candidate check, not an independent model review or an accepted merge."""

import argparse
import io
import json
import subprocess
import zipfile
from pathlib import Path

from sofa.baseline import CHECKS, CRC_PATH, allowed_crc_skip, evidence
from sofa.profile import ROOT
from sofa.sandbox import Sandbox


REV = "757a76f0ecff9652e572fd5588a2f8e4abcc7ef9"
PROBE = """
from pathlib import Path
import json, sys
from sofa.candidate_checks import git, initialize, offline_catch, run_checks, workspace, REF
state, base, timeout = sys.argv[1:]
state = Path(state) / 'experiment'
src = Path('/workspaces/b-tree')
repo = initialize(state, src, base)
offline_catch(state, src / 'build/_deps/catch2-src')
tree = workspace(state, 'object-manager-comment-probe')
path = tree / 'include/object_manager.h'
data = path.read_bytes()
old = b'// Dabase Management:'
assert data.count(old) == 1
path.write_bytes(data.replace(old, b'// Database Management:'))
git(tree, 'add', '--', 'include/object_manager.h')
git(tree, '-c', 'user.name=Sofa probe', '-c', 'user.email=probe@localhost',
    'commit', '-qm', 'Correct the spelling in the ObjectManager header overview')
head = git(tree, 'rev-parse', 'HEAD')
print(json.dumps(dict(base=base, head=head, directory=str(state), accepted_merges=0)), flush=True)
report = run_checks(tree, head, 'check-build', timeout=int(timeout), allow_crc_skip=True)
print(json.dumps(dict(report=report, ref=git(repo,'rev-parse',REF), accepted_merges=0)), flush=True)
"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--timeout", type=int, required=True, help="seconds per command")
    args = p.parse_args()
    base = json.loads((args.baseline / "manifest.json").read_text())
    box = Sandbox(ROOT.parent / "b-tree")
    configure, unit = base["checks"]
    counts, diagnostics = evidence(args.baseline / "unit-tests.log")
    blob = box.read("git", "rev-parse", REV + ":" + CRC_PATH).decode().strip()
    if not (base["base_revision"] == REV and
            all(c["revision"] == REV and c["command"] == expected[1] and c["exit_code"] == 0
                for c, expected in zip((configure, unit), CHECKS)) and configure["status"] == "passed"
            and not diagnostics and not unit["diagnostics"] and unit["expected_tests"] == counts["total"]
            and allowed_crc_skip(args.baseline / "unit-tests.log", (args.baseline / "unit-inventory.xml").read_bytes(),
                                 base["container_state"] + "/baseline", blob, counts)):
        raise ValueError("retained baseline does not qualify for the named exception")
    if args.timeout <= 0 or args.output.resolve().is_relative_to((ROOT.parent / "b-tree").resolve()):
        raise ValueError("expected positive timeout and new output outside the developer checkout")
    args.output.mkdir(exist_ok=False, parents=True)
    stage = box.read("mktemp", "-d", "/var/tmp/sofa-m14-probe.XXXXXXXX").decode().strip()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        for f in (ROOT / "sofa").glob("*.py"):
            z.write(f, f.relative_to(ROOT).as_posix())
        z.writestr("probe.py", PROBE)
    command = box.command("python3", "-c", "import io,sys,zipfile; "
                          "zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())).extractall('.')", cwd=stage)
    command.insert(2, "-i")
    subprocess.run(command, input=archive.getvalue(), check=True)
    print("Private probe:", stage, flush=True)
    with (args.output / "probe.jsonl").open("wb") as out:
        subprocess.run(box.command("python3", "probe.py", stage, REV, str(args.timeout), cwd=stage), stdout=out,
                       check=True)
    result = json.loads((args.output / "probe.jsonl").read_bytes().splitlines()[-1])
    if not result["report"]["passed"]:
        raise SystemExit("Real candidate checks did not pass: " + result["report"]["directory"])


if __name__ == "__main__":
    main()
