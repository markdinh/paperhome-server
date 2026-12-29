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
        self.assertLessEqual({"timezone", "place", "public_shop"}, set(list_app.PUBLIC))
        self.assertLessEqual(set(list_app.PUBLIC), {"timezone", "place", "public_shop", "shop_access", "shop_db"})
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
        self.assertLessEqual(set(public), set(list_app.PUBLIC))
        self.assertLessEqual(set(example) | set(public), set(SITE))


class ConfigPathTests(unittest.TestCase):
    """Production paths come from the environment, then the installation file."""

    def test_precedence(self):
        import os
        from pathlib import Path
        import runtime
        default = Path("/demo/default")
        with patch.dict(os.environ, {}, clear=False), patch.dict(SITE, {}, clear=False):
            os.environ.pop("SHOP_DB", None)
            SITE.pop("shop_db", None)
            self.assertEqual(runtime._path("SHOP_DB", "shop_db", default), default)
            SITE["shop_db"] = "/from/file.db"
            self.assertEqual(runtime._path("SHOP_DB", "shop_db", default), Path("/from/file.db"))
            os.environ["SHOP_DB"] = "/from/env.db"
            self.assertEqual(runtime._path("SHOP_DB", "shop_db", default), Path("/from/env.db"))

    def test_demo_defaults_stay_private(self):
        import runtime
        for path in (runtime.PASSWORD, runtime.SHOP_ACCESS, runtime.SHOP_DB):
            self.assertTrue(str(path).startswith(str(runtime.PRIVATE)), path)
        self.assertEqual(list_app.DB, runtime.SHOP_DB)
        self.assertEqual(list_app.ACCESS, runtime.SHOP_ACCESS)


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


class DefaultThemeTests(unittest.TestCase):
    def test_demo_default_theme(self):
        import theme_manager
        self.assertEqual(theme_manager.DEFAULT_ID, SITE.get("default_theme") or "demo-coast")


class SuitePlaceTests(unittest.TestCase):
    def test_suite_place_falls_back_to_location(self):
        import guest
        source = (ROOT / "app/guest.py").read_text()
        self.assertIn('suite_place=SITE.get("suite_place") or SITE["location"]', source)
        self.assertTrue(hasattr(guest, "SITE"))
