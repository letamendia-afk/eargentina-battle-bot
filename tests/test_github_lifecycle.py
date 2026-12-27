import unittest
from unittest.mock import Mock

from scripts.github_lifecycle import ensure_replacement


class WorkflowLifecycleTest(unittest.TestCase):
    def request(self, runs, state="active"):
        def response(path, **kwargs):
            if path == "":
                return {"state": state}
            if path.startswith("/runs?"):
                return {"workflow_runs": runs}
            if path == "/dispatches":
                return None
            raise AssertionError(path)
        return Mock(side_effect=response)

    def test_worker_excludes_own_run_and_dispatches(self):
        request = self.request([{"id": 11, "status": "in_progress"}])
        self.assertTrue(ensure_replacement(request, current_run_id="11"))
        request.assert_called_with("/dispatches", method="POST", body={"ref": "main"})

    def test_watchdog_never_interrupts_active_or_queued_worker(self):
        for status in ("in_progress", "queued", "waiting", "requested", "pending"):
            with self.subTest(status=status):
                request = self.request([{"id": 11, "status": status}])
                self.assertTrue(ensure_replacement(request))
                self.assertEqual(request.call_count, 2)

    def test_worker_does_not_dispatch_if_successor_already_queued(self):
        request = self.request([{"id": 11, "status": "in_progress"}, {"id": 12, "status": "queued"}])
        self.assertTrue(ensure_replacement(request, current_run_id="11"))
        self.assertEqual(request.call_count, 2)

    def test_watchdog_recovers_from_completed_runs(self):
        request = self.request([{"id": 11, "status": "completed"}])
        self.assertTrue(ensure_replacement(request))
        request.assert_called_with("/dispatches", method="POST", body={"ref": "main"})

    def test_disabled_workflow_not_restarted(self):
        request = self.request([], state="disabled_manually")
        self.assertFalse(ensure_replacement(request))
        request.assert_called_once_with("")

    def test_api_failure_does_not_dispatch_blindly(self):
        request = Mock(side_effect=OSError("API unavailable"))
        with self.assertRaises(OSError):
            ensure_replacement(request)
        request.assert_called_once_with("")
