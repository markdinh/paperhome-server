import os
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"app"))

class PreviewTest(unittest.TestCase):
    def test_display_allowlist(self):
        from runtime import display_ip_allowed
        client=SimpleNamespace(client=SimpleNamespace(host="192.0.2.42"))
        with patch.dict(os.environ,{"PAPERHOME_DISPLAY_IPS":""}):
            self.assertFalse(display_ip_allowed(client))
        with patch.dict(os.environ,{"PAPERHOME_DISPLAY_IPS":"192.0.2.42"}):
            self.assertTrue(display_ip_allowed(client))
            client.client.host="192.0.2.43"
            self.assertFalse(display_ip_allowed(client))
    def test_private_defaults(self):
        import guest, guest_shop, manual_refresh, solar_plan
        self.assertFalse(manual_refresh.DEFAULT["enabled"])
        self.assertEqual(guest.DEFAULT["local"],"Off")
        self.assertEqual(guest.DEFAULT["national"],"Off")
        self.assertEqual(guest.DEFAULT["name"],"")
        self.assertEqual(guest_shop.ORIGINS["local"],"")
        now=datetime.now(solar_plan.TZ)
        plan=solar_plan.plan(solar_plan.DEFAULT,now)
        self.assertGreater(len(plan),3)
        self.assertEqual(plan,sorted(set(plan)))
    def test_templates_and_theme(self):
        from jinja2 import Environment, FileSystemLoader
        from theme_manager import registry
        env=Environment(loader=FileSystemLoader(ROOT/"templates"))
        for p in (ROOT/"templates").glob("*.html"):
            env.get_template(p.name)
        self.assertIn("demo-coast",registry())
    def test_http_auth_and_protocol(self):
        from fastapi.testclient import TestClient
        from server import app
        from runtime import PASSWORD
        auth=("admin",PASSWORD.read_text().strip())
        with TestClient(app) as c:
            self.assertEqual(c.get("/settings/").status_code,401)
            self.assertEqual(c.get("/settings/",auth=auth).status_code,200)
            self.assertEqual(c.get("/display/selected.png").status_code,401)
            self.assertEqual(c.get("/display/manual").status_code,403)
            self.assertEqual(c.get("/diagnostic").status_code,403)
            image=ROOT/"output/display1.png"
            if image.exists():
                r=c.get("/display/selected.png?schedule=1",auth=auth)
                self.assertEqual(r.status_code,200)
                self.assertIn("X-PaperHome-Wakes",r.headers)
                self.assertEqual(c.head("/display/selected.png",auth=auth).status_code,200)
if __name__=="__main__":
    unittest.main()
