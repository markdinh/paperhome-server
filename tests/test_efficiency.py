from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import json
import efficiency as e


class Schedule(unittest.TestCase):
    now = datetime(2026,12,28,12,13,tzinfo=e.TZ)

    def test_normal_day(self):
        jobs = [e.job(self.now.replace(hour=h,minute=0),dict(mode='solar')) for h in range(24)]
        self.assertEqual(jobs.count('noon'),1)
        self.assertEqual([h for h, job in enumerate(jobs) if job == 'cache'], [3, 10, 15, 21])
        self.assertEqual(jobs[6],'idle')
        self.assertEqual(e.job(self.now.replace(hour=6,minute=0),e.DEFAULT),'scheduled')

    def test_guest(self):
        self.assertTrue(e.guest_due(dict(guest=dict(name='Test',arrival='2026-12-27',departure='2026-12-28')),self.now.date()))
        self.assertFalse(e.guest_due({},self.now.date()))

    def test_noon(self):
        with TemporaryDirectory() as folder:
            base=Path(folder)
            private=base/'data/private'
            private.mkdir(parents=True)
            out=base/'output'
            out.mkdir()
            for i in (1,2):
                (out/f'display{i}.png').touch()
            stamp=self.now.replace(minute=0).isoformat()
            (private/'calendar_cache.json').write_text(json.dumps(dict(last_success=stamp)))
            ha=private/'ha_cache.json'
            ha.write_text(json.dumps(dict(weather_updated=stamp)))
            def mark():
                (out/e.MARKER).write_text(json.dumps(dict(date='2026-12-28',images=e.image_stamps(base),sources=e.cache_stamps(base))))
            mark()
            self.assertTrue(e.noon_ready(base,{},self.now))
            self.assertFalse(e.noon_ready(base,{},self.now.replace(minute=19)))
            self.assertFalse(e.noon_ready(base,dict(display_layout='guest-portrait'),self.now))
            ha.write_text(json.dumps(dict(weather_updated=stamp,errors={'todo.test':'failure'})))
            mark()
            self.assertFalse(e.noon_ready(base,{},self.now))
            self.assertTrue(e.source_warnings(base,self.now))
