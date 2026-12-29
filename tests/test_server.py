"""Run with PYTHONPATH=app python -m unittest discover -s tests."""
import json
from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

import calendar_view
from calendar_sync import deduplicate
from guest import validate, DEFAULT

class ServerTest(unittest.TestCase):
    def test_rolling_year_and_duplicates(self):
        now = datetime(2026,12,31,12,tzinfo=ZoneInfo('America/Los_Angeles'))
        event = dict(start='2027-01-01T09:00:00-08:00',end='2027-01-01T10:00:00-08:00',
                     all_day=False,private=False,title='Brunch',series=None)
        sources = {}
        selected = []
        for owner in ['Person A','Person B']:
            selected.append(dict(owner=owner,account=owner,id='calendar'))
            sources[json.dumps([owner,'calendar'])] = dict(events=[dict(event,identity=owner)])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'cache'
            path.write_text(json.dumps(dict(sources=sources)))
            with patch.object(calendar_view,'CACHE',path), patch.object(calendar_view,'load_settings',return_value=dict(google_selected_calendars=selected)):
                result = calendar_view.build_calendar(now)
        days = result['calendar_days']
        self.assertEqual([len(days),days[0]['number'],days[-1]['number']],[28,27,23])
        self.assertTrue(days[4]['today'])
        self.assertEqual(len(days[5]['events']),1)
        self.assertEqual([e['owner'] for e in result['upcoming_events']],['Shared'])
        a = dict(event,identity='a',owner='Person A')
        b = dict(event,identity='b',owner='Person B',start='2027-01-01T09:10:00-08:00')
        self.assertEqual(len(deduplicate([a,b])),2)

    def test_guest_dates(self):
        valid = dict(DEFAULT,name='Alex',arrival='2026-12-31',departure='2027-01-02')
        self.assertEqual(validate(valid),valid)
        for bad in [dict(valid,departure='2026-01-01'),dict(valid,arrival=''),dict(valid,local='unknown')]:
            with self.assertRaises(ValueError):
                validate(bad)
