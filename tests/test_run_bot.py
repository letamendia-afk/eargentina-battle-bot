import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from scripts.run_bot import supervise


class BotSupervisorTest(unittest.TestCase):
    def test_failed_process_recovers_in_the_same_job(self):
        with tempfile.TemporaryDirectory() as folder:
            marker = Path(folder) / "runs"
            worker = (
                "import sys; from pathlib import Path; p=Path(sys.argv[1]); "
                "n=int(p.read_text()) if p.exists() else 0; p.write_text(str(n+1)); "
                "sys.exit(1 if n == 0 else 78)"
            )
            code = supervise([sys.executable, "-c", worker, str(marker)], retry_delays=(0, 0, 0))
            self.assertEqual(marker.read_text(), "2")
            self.assertEqual(code, 78)

    def test_backoff_has_a_limit_and_preserves_the_failure_code(self):
        with tempfile.TemporaryDirectory() as folder:
            marker = Path(folder) / "runs"
            worker = "import sys; open(sys.argv[1], 'a').write('x'); sys.exit(7)"
            code = supervise([sys.executable, "-c", worker, str(marker)], retry_delays=(0, 0, 0))
            self.assertEqual(marker.read_text(), "xxxx")
            self.assertEqual(code, 7)

    def test_renewal_is_requested_once_without_stopping_worker(self):
        calls = []
        def renew():
            calls.append(time.monotonic())
            return True
        code = supervise(
            [sys.executable, "-c", "import time, sys; time.sleep(0.9); sys.exit(78)"],
            renew=renew, renew_after=0.05, renew_retry=0.01,
        )
        self.assertEqual(code, 78)
        self.assertEqual(len(calls), 1)

    def test_failed_renewal_retries_then_stops_dispatching(self):
        calls = []
        def renew():
            calls.append(time.monotonic())
            return len(calls) > 1
        code = supervise(
            [sys.executable, "-c", "import time, sys; time.sleep(0.9); sys.exit(78)"],
            renew=renew, renew_after=0.05, renew_retry=0.01,
        )
        self.assertEqual(code, 78)
        self.assertEqual(len(calls), 2)

    @unittest.skipUnless(os.name == "posix", "GitHub uses a Linux runner")
    def test_job_cancellation_stops_child_without_restarting_it(self):
        with tempfile.TemporaryDirectory() as folder:
            started = Path(folder) / "starts"
            stopped = Path(folder) / "stopped"
            worker = (
                "import signal, sys, time; from pathlib import Path; "
                "signal.signal(signal.SIGTERM, lambda *a: "
                "(Path(sys.argv[2]).touch(), sys.exit(0))); "
                "open(sys.argv[1], 'a').write('x'); time.sleep(60)"
            )
            runner = (
                "import sys; from scripts.run_bot import supervise; "
                "sys.exit(supervise(sys.argv[1:], retry_delays=(0, 0, 0)))"
            )
            child = subprocess.Popen(
                [sys.executable, "-c", runner, sys.executable, "-c", worker, str(started), str(stopped)]
            )
            try:
                deadline = time.monotonic() + 5
                while not started.exists() and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(started.exists())
                child.send_signal(signal.SIGTERM)
                self.assertEqual(child.wait(timeout=8), 0)
                self.assertTrue(stopped.exists())
                self.assertEqual(started.read_text(), "x")
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()
