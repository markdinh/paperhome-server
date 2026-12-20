"""Local deployment configuration; no private settings in the source tree."""
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo
from ipaddress import ip_address

BASE = Path(__file__).resolve().parents[1]
PRIVATE = BASE / "data/private"
TZ_NAME = os.getenv("PAPERHOME_TIMEZONE", "UTC")
TZ = ZoneInfo(TZ_NAME)
CHROMIUM = os.getenv("PAPERHOME_CHROMIUM", "/usr/bin/chromium")
PASSWORD = Path(os.getenv("PAPERHOME_ADMIN_PASSWORD_FILE", str(PRIVATE / "admin-password")))
SHOP_ACCESS = Path(os.getenv("SHOP_ACCESS", str(PRIVATE / "shop-access/current.json")))
SHOP_DB = Path(os.getenv("SHOP_DB", str(PRIVATE / "shop/list.db")))
DIAGNOSTIC_LOG = Path(os.getenv("PAPERHOME_DIAGNOSTIC_LOG", str(PRIVATE / "tizen-diagnostics.log")))

def display_ip_allowed(request, allow_local=False):
    try:
        actual = ip_address(request.client.host)
        configured = [ip_address(s.strip()) for s in os.getenv("PAPERHOME_DISPLAY_IPS", "").split(",") if s.strip()]
        return actual in configured or (allow_local and actual.is_loopback)
    except (AttributeError, ValueError):
        return False

def font_uri(name):
    p = BASE / "assets/fonts" / (name + ".ttf")
    if p.is_file():
        return p.as_uri()
    serif = name in ("sourceserif4", "bitter", "allura")
    filename = "LiberationSerif-Regular.ttf" if serif else "LiberationSans-Regular.ttf"
    for family in ("liberation2", "liberation"):
        p = Path("/usr/share/fonts/truetype") / family / filename
        if p.is_file():
            return p.as_uri()
    return (BASE/"assets/fonts"/(name+".ttf")).as_uri()
