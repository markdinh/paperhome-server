import fcntl
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import guest_refresh
import manual_refresh
import render
import render_cooldown as gate


class CooldownTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base/'data/private').mkdir(parents=True)
        self.out = self.base/'output'
        self.out.mkdir()
        for n in range(1,5):
            p = self.out/f'display{n}.png'
            p.touch()
            os.utime(p,(100,100))
        for obj, key, val in [(render,'OUT',self.out),(guest_refresh,'OUT',self.out),
                              (guest_refresh,'BASE',self.base),(manual_refresh,'BASE',self.base)]:
            self.enterContext(patch.object(obj,key,val))
        self.enterContext(patch('manual_refresh.load_settings',return_value={}))
        self.clock=self.enterContext(patch('time.time',return_value=120))
        self.enterContext(patch('settings.load_settings',return_value={}))
        self.enterContext(patch('manual_refresh.config',return_value={'interval':60}))
        self.enterContext(patch.dict(os.environ,PAPERHOME_MANUAL_RENDER='0'))

    def test_recent_scheduled_publication_satisfies_manual(self):
        with patch('subprocess.run') as run:
            with patch.object(manual_refresh, 'started', 0), patch.object(manual_refresh, 'status', 'running'):
                manual_refresh.worker()
                self.assertEqual(manual_refresh.status, 'ready')
                self.assertEqual(manual_refresh.started, float('-inf'))
            run.assert_not_called()
        self.assertEqual(gate.remaining(self.out),40)
        (self.out/'display3.png').unlink()
        self.assertEqual(gate.remaining(self.out),0)

    def test_schedule_after_manual_coalesces_and_rechecks(self):
        # A display shows a guest layout, so the full publication includes guest images.
        self.enterContext(patch('settings.load_settings',return_value={'display_layout':'guest-portrait'}))
        with patch.object(render,'render') as home, patch.object(guest_refresh,'refresh_locked') as guest:
            render.main()
            render.main()
            self.assertTrue(gate.pending(self.out).exists())
            with patch('subprocess.run',side_effect=lambda *a,**kw: render.main()) as run:
                guest_refresh.service_queue()
                run.assert_not_called()
                self.clock.return_value=160
                with (self.base/'data/private/sync.lock').open('a') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX)
                    guest_refresh.service_queue()
                    run.assert_not_called()
                guest_refresh.service_queue()
                run.assert_called_once()
            home.assert_called_once()
            guest.assert_called_once_with(scheduled=True,force=False)
            self.assertFalse(gate.pending(self.out).exists())

    def test_queued_publication_clears_when_guests_not_needed(self):
        with patch.object(render,'render') as home, patch.object(guest_refresh,'refresh_locked') as guest:
            gate.pending(self.out).touch()
            self.clock.return_value=1000  # outside the shared cooldown
            render.main()
            home.assert_called_once()
            guest.assert_not_called()
            self.assertFalse(gate.pending(self.out).exists())

    def test_guest_obeys_longer_shared_interval(self):
        self.clock.return_value=450
        with patch('settings.load_settings',return_value={'manual_refresh':{'interval':600}}), \
             patch.object(guest_refresh,'perform') as perform, patch.object(guest_refresh,'revision',return_value=[0,1,1]):
            guest_refresh.refresh_locked()
            perform.assert_not_called()
            self.clock.return_value=700
            guest_refresh.refresh_locked()
            perform.assert_called_once()
