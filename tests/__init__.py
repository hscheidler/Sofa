"""The test suite runs with an isolated operator state home.

A controller launched against a fresh temporary project writes its provider-budget cache under
``$XDG_STATE_HOME/sofa/projects/<hash(path)>/``. Without isolation every test that drives a controller against
a temp repo mints a new project state directory in the real ``XDG_STATE_HOME`` (381 had accumulated), so force
the whole suite onto a throwaway state home. A test that wants its own may still override it.
"""

import os
import tempfile

os.environ["XDG_STATE_HOME"] = tempfile.mkdtemp(prefix="sofa-test-state-")
