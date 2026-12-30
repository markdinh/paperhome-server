"""Guest render rule, stale weather label and once-a-day photo retries."""
import os
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import efficiency
import evening_pair
import render
import weather_freshness as wf

TZ = ZoneInfo("America/Los_Angeles")


class GuestRenderRuleTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)
        for n in (3, 4):
            (self.out / f"display{n}.png").touch()
        override = patch.object(render, "OUT", self.out)
        override.start()
        self.addCleanup(override.stop)
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("PAPERHOME_MAIN_ONLY", None)

    def needed(self, prefs):
        with patch("settings.load_settings", return_value=prefs):
            return render.guest_images_needed()

    def test_no_stay_and_no_guest_layout(self):
        self.assertFalse(self.needed({}))

    def test_active_stay(self):
        today = datetime.now(efficiency.TZ).date().isoformat()
        self.assertTrue(self.needed(dict(guest=dict(name="Test", arrival=today, departure=today))))

    def test_guest_layout(self):
        self.assertTrue(self.needed(dict(second_display_layout="guest-landscape")))

    def test_missing_images_are_rendered(self):
        (self.out / "display4.png").unlink()
        self.assertTrue(self.needed({}))

    def test_caller_decides(self):
        os.environ["PAPERHOME_MAIN_ONLY"] = "0"
        self.assertTrue(self.needed({}))
        os.environ["PAPERHOME_MAIN_ONLY"] = "1"
        today = datetime.now(efficiency.TZ).date().isoformat()
        self.assertFalse(self.needed(dict(guest=dict(name="Test", arrival=today, departure=today))))


class StaleWeatherTest(unittest.TestCase):
    now = datetime(2026, 12, 30, 13, 30, tzinfo=TZ)

    def label(self, updated):
        return wf.stale_label(dict(weather=dict(temperature=60), weather_updated=updated.isoformat()), self.now)

    def test_fresh_weather_has_no_label(self):
        self.assertEqual(self.label(self.now - timedelta(hours=2, minutes=59)), "")

    def test_old_weather_today(self):
        self.assertEqual(self.label(self.now.replace(hour=9, minute=0)), "Weather as of 9:00 AM")

    def test_old_weather_yesterday(self):
        self.assertEqual(self.label(self.now.replace(day=29, hour=21, minute=5)), "Weather as of Tue 9:05 PM")

    def test_no_weather_no_label(self):
        self.assertEqual(wf.stale_label({}, self.now), "")

    def test_log_text(self):
        cache = dict(weather_updated=self.now.replace(hour=9, minute=0).isoformat())
        self.assertEqual(wf.age_text(cache, self.now), "cached from 2026-12-30 09:00, 4.5 h old")


class PhotoRetryTest(unittest.TestCase):
    def test_missing_portrait_is_searched_once_a_day(self):
        today = date(2026, 12, 30)
        with TemporaryDirectory() as folder:
            pair = Path(folder) / "pairs"
            wide_entry = dict(width=3840, height=2160, day=str(today))
            with patch.object(evening_pair, "PAIR", pair), \
                 patch.object(evening_pair, "read_day",
                              side_effect=lambda day, path: wide_entry if path == evening_pair.CACHE else None), \
                 patch.object(evening_pair, "candidates", return_value=["2025-01-01", "2025-01-02"]), \
                 patch.object(evening_pair, "download", return_value=dict(wide_entry, portrait=None)) as download, \
                 patch.object(evening_pair, "logging"):
                evening_pair.prepare(today)
                first = download.call_count
                evening_pair.prepare(today)
                self.assertEqual(download.call_count, first)
                self.assertGreater(first, 0)
                self.assertEqual((pair / "portrait" / f"{today}.miss").read_text(), str(today))
                evening_pair.prepare(today + timedelta(days=1))
                self.assertGreater(download.call_count, first)


if __name__ == "__main__":
    unittest.main()
