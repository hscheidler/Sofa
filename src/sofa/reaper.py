"""PID-1 init for a step's PID namespace.

The controller runs each step as PID 1 of an ``unshare --pid`` namespace. Any grandchild that outlives its
parent (a sandboxed ``git`` started with ``bwrap --new-session``, a fixture a test forks and kills) is
reparented to PID 1. A plain Python process never reaps unrelated children, so those become zombies for the
step's whole life. This reaper waits on every child, forwards the termination signals it receives to the
worker, and exits with the worker's status.
"""

import os
import signal
import sys


def _forward(child, number):
    try:
        os.kill(child, number)
    except (ProcessLookupError, PermissionError):
        pass


def main(argv):
    if not argv:
        print("reaper: missing command", file=sys.stderr)
        return 2
    child = os.fork()
    if child == 0:
        try:
            os.execvp(argv[0], argv)
        except OSError as exc:
            print("reaper: cannot exec %s: %s" % (argv[0], exc), file=sys.stderr)
            os._exit(127)
    for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT):
        signal.signal(number, lambda signum, frame: _forward(child, signum))
    code = 0
    while True:
        try:
            pid, status = os.wait()
        except ChildProcessError:
            break
        if pid == child:
            code = os.waitstatus_to_exitcode(status)
    return code


if __name__ == "__main__":
    arguments = sys.argv[1:]
    if arguments[:1] == ["--"]:
        arguments = arguments[1:]
    sys.exit(main(arguments))
