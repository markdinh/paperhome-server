"""Installation configuration: paths, site settings and display access checks.

No private values live in the source tree. Site settings are read from, highest
priority first:

1. environment variables (``PAPERHOME_*``, see ``examples/runtime.env``),
2. ``data/private/installation.local.json`` (ignored by Git),
3. ``examples/installation.example.json`` (neutral demo values).

``shopping/public.local.json`` (or ``shopping/public.example.json``) supplies the
values shared with the separately deployed guest shopping service.
"""
import json
import os
from ipaddress import ip_address, ip_network
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

BASE = ROOT = Path(__file__).resolve().parents[1]
PRIVATE = BASE / "data/private"


def _read(local, example):
    path = BASE / local
    return json.loads((path if path.exists() else BASE / example).read_text())


SITE = _read("data/private/installation.local.json", "examples/installation.example.json")
PUBLIC = _read("shopping/public.local.json", "shopping/public.example.json")
for _key in ("timezone", "public_shop", "place"):
    if _key in PUBLIC:
        SITE[_key] = PUBLIC[_key]

# Environment overrides (documented in README and examples/runtime.env).
if os.getenv("PAPERHOME_TIMEZONE"):
    SITE["timezone"] = os.environ["PAPERHOME_TIMEZONE"]
if os.getenv("PAPERHOME_LATITUDE") or os.getenv("PAPERHOME_LONGITUDE"):
    SITE["coordinates"] = [float(os.getenv("PAPERHOME_LATITUDE", "0")),
                           float(os.getenv("PAPERHOME_LONGITUDE", "0"))]
if os.getenv("PAPERHOME_SHOP_LOCAL_URL"):
    SITE["local_shop"] = os.environ["PAPERHOME_SHOP_LOCAL_URL"]
if os.getenv("PAPERHOME_SHOP_PUBLIC_URL"):
    SITE["public_shop"] = os.environ["PAPERHOME_SHOP_PUBLIC_URL"]
if os.getenv("PAPERHOME_DISPLAY_IPS") is not None:
    _ips = [s.strip() for s in os.environ["PAPERHOME_DISPLAY_IPS"].split(",") if s.strip()]
    SITE["display"] = _ips[0] if _ips else ""
    SITE["second_display"] = _ips[1] if len(_ips) > 1 else ""

SITE.setdefault("owners", ["Person A", "Person B"])
SITE.setdefault("location", "Home")
SITE.setdefault("place", "Guest suite")
SITE.setdefault("display", "")
SITE.setdefault("second_display", "")
SITE.setdefault("local_shop", "")
SITE.setdefault("public_shop", "")


def _validate(site):
    ZoneInfo(site["timezone"])
    network = ip_network(site["network"])
    displays = [ip_address(v) for v in (site["display"], site["second_display"]) if v]
    if any(d not in network for d in displays):
        raise ValueError("Displays must belong to the configured network")
    if len(displays) != len(set(displays)):
        raise ValueError("Displays must have distinct addresses")
    if site.get("guest_network"):
        ip_network(site["guest_network"])
    if len(site["owners"]) != 2 or len(set(site["owners"] + ["Shared"])) != 3:
        raise ValueError("Specify two distinct calendar owners")
    for key in ("dashboard", "local_shop", "public_shop"):
        if not site.get(key):
            continue
        url = urlsplit(site[key])
        if (url.scheme not in ("http", "https") or not url.hostname or url.username is not None
                or url.query or url.fragment or url.path):
            raise ValueError("Expected bare origin for " + key)


_validate(SITE)

TZ_NAME = SITE["timezone"]
TZ = ZoneInfo(TZ_NAME)
CHROMIUM = os.getenv("PAPERHOME_CHROMIUM", "/usr/bin/chromium")
def _path(env: str, key: str, default: Path) -> Path:
    """Environment first, then the installation file, then the demo default."""
    return Path(os.getenv(env) or SITE.get(key) or default)


PASSWORD = _path("PAPERHOME_ADMIN_PASSWORD_FILE", "admin_password_file", PRIVATE / "admin-password")
SHOP_ACCESS = _path("SHOP_ACCESS", "shop_access", PRIVATE / "shop-access/current.json")
SHOP_DB = _path("SHOP_DB", "shop_db", PRIVATE / "shop/list.db")
WIKIMEDIA_USER_AGENT = os.getenv("PAPERHOME_WIKIMEDIA_USER_AGENT") or SITE.get("wikimedia_user_agent") or ""
DIAGNOSTIC_LOG = Path(os.getenv("PAPERHOME_DIAGNOSTIC_LOG", str(PRIVATE / "tizen-diagnostics.log")))


def display_ips():
    # Read the environment at call time so tests and service managers can override it.
    if os.getenv("PAPERHOME_DISPLAY_IPS") is not None:
        return [ip_address(s.strip()) for s in os.environ["PAPERHOME_DISPLAY_IPS"].split(",") if s.strip()]
    return [ip_address(v) for v in (SITE["display"], SITE["second_display"]) if v]


def display_ip_allowed(request, allow_local=False):
    """True only for configured display addresses (and loopback when allowed)."""
    try:
        actual = ip_address(request.client.host)
        return actual in display_ips() or (allow_local and actual.is_loopback)
    except (AttributeError, ValueError):
        return False


def guest_network_allowed(request):
    """Optional: let devices on ``guest_network`` fetch guest images without signing in."""
    try:
        actual = ip_address(request.client.host)
        return actual.is_loopback or bool(SITE.get("guest_network")) and actual in ip_network(SITE["guest_network"])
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
