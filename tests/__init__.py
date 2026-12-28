"""The test suite runs with an isolated operator state home and temp directory.

A controller launched against a fresh temporary project writes its provider-budget cache under
``$XDG_STATE_HOME/sofa/projects/<hash(path)>/``. Without isolation every test that drives a controller against
a temp repo mints a new project state directory in the real ``XDG_STATE_HOME`` (381 had accumulated), so force
the whole suite onto a throwaway state home. A test that wants its own may still override it.

The throwaway root also contains the suite's temporary directory and is removed when the test process exits.
Previously every test process left its state directory behind, and tests that called mkdtemp without their own
cleanup leaked hundreds of thousands of fixture directories into TMPDIR; enough to exhaust the tmpfs inode
table and make SQLite-backed reports fail with ``unable to open database file``.
"""

import atexit
import os
import shutil
import tempfile

_ROOT = tempfile.mkdtemp(prefix="sofa-test-")
_STATE = os.path.join(_ROOT, "state")
_TMP = os.path.join(_ROOT, "tmp")
os.makedirs(_STATE, exist_ok=True)
os.makedirs(_TMP, exist_ok=True)
os.environ["XDG_STATE_HOME"] = _STATE
os.environ["TMPDIR"] = _TMP
tempfile.tempdir = _TMP
atexit.register(shutil.rmtree, _ROOT, ignore_errors=True)
