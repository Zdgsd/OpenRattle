"""Observe real Bubblewrap child cleanup independently of the sandbox result."""
import os
import select
import signal
import tempfile
import unittest
from pathlib import Path
from subprocess import Popen
from unittest.mock import patch

from openrattle_cli import runner
from openrattle_cli.workspace import Refused


PASSING = """import os, unittest
class Example(unittest.TestCase):
    def test_directory(self):
        self.assertEqual(os.getcwd(), '/work')
"""

# Keep the writer alive through the output limit using pipe backpressure. The
# alarm bounds the fixture even if the runner stops reading and fails to kill it.
WRITER = """import fcntl, os, signal, unittest
class Example(unittest.TestCase):
    def test_output(self):
        signal.alarm(10)
        capacity = fcntl.fcntl(1, fcntl.F_GETPIPE_SZ)
        os.write(1, b'ready' + b'x' * (capacity + 32768))
"""


@unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
class ExecutorTests(unittest.TestCase):
    def capture(self, *args, **kwargs):
        child = self.child = Popen(*args, **kwargs)
        self.addCleanup(self.cleanup, child)
        assert child.stdout is not None
        self.pipe = os.dup(child.stdout.fileno())
        self.addCleanup(os.close, self.pipe)
        return child

    def cleanup(self, child):
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)

    def sandbox(self, source):
        binary = Path(os.environ["OPENRATTLE_TEST_BWRAP"])
        self.assertTrue(binary.is_absolute())
        with tempfile.TemporaryDirectory() as folder, patch.object(runner, "BWRAP", binary), \
                patch.object(runner.subprocess, "Popen", self.capture):
            Path(folder, "test_fixture.py").write_text(source)
            return runner.sandbox(folder)

    def status(self):
        # A poll() here could itself reap a zombie and hide a missing wait.
        return os.waitid(os.P_PID, self.child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)

    def assert_reaped(self, code):
        with self.assertRaises(ChildProcessError):
            self.status()
        self.assertEqual(self.child.returncode, code)
        self.assertTrue(self.child.stdout is not None and self.child.stdout.closed)
        # Bubblewrap's exit alone doesn't tell us whether a writer survived.
        poller = select.poll()
        poller.register(self.pipe, select.POLLHUP)
        self.assertEqual(poller.poll(5000), [(self.pipe, select.POLLHUP)])

    def test_normal_return(self):
        code, report = self.sandbox(PASSING)
        self.assertEqual((code, runner.clean_count(report)), (0, 1))
        self.assert_reaped(0)

    def test_output_limit(self):
        with self.assertRaisesRegex(Refused, "16 KiB of output"):
            self.sandbox(WRITER)
        self.assert_reaped(-signal.SIGKILL)

    def check_stop(self, *, interrupt):
        def read(fd, size):
            chunk = os.read(fd, size)
            self.assertTrue(chunk.startswith(b"ready"), chunk[:80])
            self.assertIsNone(self.status())
            if interrupt:
                raise KeyboardInterrupt
            clock.monotonic.return_value = runner.SECONDS
            return chunk

        with patch.object(runner, "os", wraps=os) as host, patch.object(runner, "time") as clock:
            host.read.side_effect = read
            clock.monotonic.return_value = 0
            expected = self.assertRaises(KeyboardInterrupt) if interrupt else self.assertRaisesRegex(Refused, "time limit")
            with expected:
                self.sandbox(WRITER)
            host.read.assert_called_once()
        self.assert_reaped(-signal.SIGKILL)

    def test_interrupt_during_output(self):
        self.check_stop(interrupt=True)

    def test_timeout_during_output(self):
        self.check_stop(interrupt=False)
