"""Exercise the public/private split without relying on actual addresses."""
import json
import unittest
from unittest.mock import patch
from installation import ROOT, SITE
import settings
from guest_shop import ORIGINS
from shopping import list_app


class InstallationTests(unittest.TestCase):
    def test_shop_config_is_public_only(self):
        self.assertEqual(set(list_app.PUBLIC), {"timezone", "place", "public_shop"})
        self.assertEqual(ORIGINS["public"], list_app.PUBLIC["public_shop"])
        self.assertEqual(SITE["timezone"], list_app.PUBLIC["timezone"])

    def test_settings_html(self):
        with patch.object(settings, "BASE", ROOT), patch.dict(SITE, {
            "location": "L'Île <North>", "owners": ["A</script>", "B"]
        }):
            html = settings.settings_page().body.decode()
        self.assertNotIn("A</script>", html)
        self.assertIn(r"A\u003c/script>", html)
        for key in ("__PLACE", "__OWNERS__", "__ZONE__", "__SHOP_"):
            self.assertNotIn(key, html)

    def test_examples(self):
        example = json.loads((ROOT / "examples/installation.example.json").read_text())
        public = json.loads((ROOT / "shopping/public.example.json").read_text())
        self.assertEqual(set(public), set(list_app.PUBLIC))
        self.assertLessEqual(set(example) | set(public), set(SITE))


class HouseholdHookTests(unittest.TestCase):
    """Installation-specific content is configuration, not code."""

    def test_demo_has_no_household_content(self):
        import coastal_tides, guest
        self.assertEqual(coastal_tides.STATION, "")
        self.assertIsNone(coastal_tides.guest_tides(ROOT, None, None))
        self.assertEqual(guest.DEFAULT["local"], "Off")
        self.assertEqual(list(guest.LOCAL_FEEDS), ["Local news"])

    def test_scene_aliases(self):
        import guest
        with patch.dict(SITE, {"scene_aliases": {"Old cove": "Headland"}}), \
             patch.object(guest, "load_settings", return_value={"guest": {"scene": "Old cove"}}):
            self.assertEqual(guest.current_preferences()["scene"], "Headland")

    def test_settings_page_feed_options(self):
        with patch.object(settings, "BASE", ROOT):
            html = settings.settings_page().body.decode()
        self.assertIn("<option>Local news</option>", html)
        self.assertNotIn("__LOCAL_FEED_OPTIONS__", html)
