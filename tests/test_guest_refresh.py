import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import guest_refresh as worker


class GuestRefreshTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.signal = root / "changed"
        self.signal.touch()
        self.clock = 2000000000
        self.content = "first"
        def publish(*_):
            for n in (3, 4):
                (root / f"display{n}.png").touch()
        for name, value in (("OUT", root), ("ACCESS", root/"current.json")):
            override = patch.object(worker, name, value)
            override.start()
            self.addCleanup(override.stop)
        self.publish = self.mock(worker, "publish", publish)
        self.mock(worker, "prepare", lambda: (self.content, None, None))
        self.mock(worker.time, "time", lambda: self.clock)

    def mock(self, obj, key, fn):
        override = patch.object(obj, key, side_effect=fn)
        self.addCleanup(override.stop)
        return override.start()

    def change(self, content):
        self.content = content
        os.utime(self.signal, (self.clock, self.clock))

    def test_burst_and_scheduled_share_deadline(self):
        worker.refresh_locked()
        self.clock += 10
        self.change("add")
        worker.refresh_locked()
        self.clock += 299
        self.change("checked")
        worker.refresh_locked(scheduled=True)
        self.assertEqual(self.publish.call_count, 1)
        self.assertNotEqual(worker.state()["revision"], worker.revision())
        self.clock += 1
        worker.refresh_locked()
        self.assertEqual(self.publish.call_count, 2)
        self.assertEqual(worker.state()["digest"], "checked")
        self.assertEqual(worker.state()["revision"], worker.revision())
        self.clock += 301
        worker.refresh_locked(scheduled=True)
        self.assertEqual(self.publish.call_count, 2)

    def test_first_edit_after_idle_waits_and_survives_restart(self):
        worker.refresh_locked()
        self.clock += 3600
        self.change("bread")
        worker.refresh_locked()
        self.assertEqual(self.publish.call_count, 1)
        self.assertEqual(worker.remaining(worker.state()), 300)
        self.clock += 240
        self.change("bread and milk")
        worker.refresh_locked()
        self.assertEqual(worker.remaining(worker.state()), 60)
        self.clock += 59
        worker.refresh_locked(scheduled=True)
        self.assertEqual(self.publish.call_count, 1)
        self.clock += 1
        worker.refresh_locked()
        self.assertEqual(self.publish.call_count, 2)
        self.assertEqual(worker.state()["digest"], "bread and milk")
        self.assertNotIn("batch_due", worker.state())
        self.clock += 1
        self.change("new batch")
        worker.refresh_locked()
        self.assertEqual(worker.remaining(worker.state()), 300)

    def test_change_during_render_is_not_lost(self):
        original = self.publish.side_effect
        def late(*args):
            original(*args)
            self.change("late arrival")
        self.publish.side_effect = late
        worker.refresh_locked()
        self.assertNotEqual(worker.state()["revision"], worker.revision())
        self.clock += 300
        self.publish.side_effect = original
        worker.refresh_locked()
        self.assertEqual(worker.state()["digest"], "late arrival")

    def test_failure_does_not_acknowledge_revision(self):
        self.publish.side_effect = RuntimeError("renderer failed")
        with self.assertRaises(RuntimeError):
            worker.refresh_locked()
        self.assertNotEqual(worker.state().get("revision"), worker.revision())

    def test_manual_bypasses_delay_and_digest_only_once(self):
        worker.refresh_locked(scheduled=True)
        self.assertEqual(self.publish.call_count, 1)
        self.clock += 1
        worker.refresh_locked(scheduled=True, force=True)
        self.assertEqual(self.publish.call_count, 2)
        self.clock += 301
        worker.refresh_locked(scheduled=True)
        self.assertEqual(self.publish.call_count, 2)
        self.change("new groceries")
        worker.refresh_locked()
        self.assertIn("batch_due", worker.state())
        worker.refresh_locked(scheduled=True, force=True)
        self.assertEqual(self.publish.call_count, 3)
        self.assertNotIn("batch_due", worker.state())
