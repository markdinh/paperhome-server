import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import daily_photo as photos


class DailyPhotoTests(unittest.TestCase):
    def test_original_never_accepted(self):
        original = "https://upload.wikimedia.org/wikipedia/commons/a/ab/photo.jpg"
        with self.assertRaises(ValueError):
            photos.rendition(dict(url=original, thumburl=original))

    def test_rollover_and_outage(self):
        today = date(2026, 12, 18)
        yesterday = today - timedelta(days=1)
        tomorrow = today + timedelta(days=1)
        jpeg = photos.encode(photos.Image.new("RGB", (20, 20)))
        def fake(day):
            return dict(day=str(day), credit="Example", image=jpeg,
                        portrait=jpeg, width=20, height=20)
        with tempfile.TemporaryDirectory() as tmp, patch.object(photos,"download",side_effect=fake) as get:
            folder = Path(tmp)
            photos.refresh(today, folder)
            photos.refresh(today, folder)
            self.assertEqual(get.call_count, 3)
            self.assertEqual(photos.cached(today, True, folder)["day"], str(today))
            (folder/f"{today}.json").write_text("broken")
            get.side_effect = OSError("offline")
            photos.refresh(today, folder)
            self.assertEqual(photos.cached(today, True, folder)["day"], str(yesterday))
            self.assertEqual(photos.cached(tomorrow, False, folder)["day"], str(tomorrow))
            get.side_effect = fake
            photos.refresh(tomorrow, folder)
            self.assertEqual(len(list(folder.glob("*.json"))), 3)
            self.assertFalse((folder/f"{yesterday}.json").exists())
