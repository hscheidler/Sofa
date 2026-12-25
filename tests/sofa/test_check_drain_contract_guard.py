'''Contract guards for the bounded post-kill drain in sofa.checks._subprocess (criterion c1).

The timeout path must drain captured pipes through the bounded reader, never by calling
Popen.communicate() again without a timeout. The record must keep exit 124 and the output written
before the timeout, with the drained tail reported once.
'''

import os
import signal
import subprocess
import unittest
from unittest import mock

from sofa import checks


class _FakePopen:
    def __init__(self, stdout, created):
        self.pid = 424242
        self.stdout = stdout
        self.stderr = None
        self.unbounded_communicate_calls = 0
        self.wait_timeouts = []
        created.append(self)

    def communicate(self, timeout=None):
        if timeout is None:
            self.unbounded_communicate_calls += 1
            return '', ''
        raise subprocess.TimeoutExpired('cmd', timeout, output='pre-timeout\n')

    def wait(self, timeout=None):
        self.wait_timeouts.append(timeout)
        return 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class BoundedDrainContractTests(unittest.TestCase):
    def test_timeout_path_uses_the_bounded_drain_not_an_unbounded_communicate(self):
        read_fd, write_fd = os.pipe()
        os.close(write_fd)
        stdout = os.fdopen(read_fd, 'rb', buffering=0)
        created = []

        def make_popen(*args, **kwargs):
            return _FakePopen(stdout, created)

        try:
            with mock.patch.object(checks.subprocess, 'Popen', make_popen), \
                    mock.patch.object(checks.os, 'killpg') as killpg:
                report = checks.run(
                    '.',
                    [{'name': 'cmd', 'cmd': 'cmd', 'expect': 'exit-zero'}],
                    timeout=1.0,
                )
        finally:
            stdout.close()

        self.assertEqual(len(created), 1)
        fake = created[0]
        record = report['checks'][0]
        self.assertEqual(fake.unbounded_communicate_calls, 0)
        killpg.assert_called_once_with(fake.pid, signal.SIGKILL)
        self.assertEqual(record['exit'], 124)
        self.assertFalse(report['passed'])
        self.assertEqual(record['output'], 'pre-timeout\ntimed out')

    def test_pre_timeout_output_and_drained_tail_are_reported_once(self):
        exc = subprocess.TimeoutExpired('cmd', 1.0, output='early-token\n')
        checks._absorb(exc, 'early-token\n', 'late-token\n')
        self.assertEqual(exc.output, 'early-token\nlate-token\n')
        self.assertIsNone(exc.stderr)


if __name__ == '__main__':
    unittest.main()
