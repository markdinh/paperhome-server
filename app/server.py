from pathlib import Path
from fastapi.responses import JSONResponse

from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from settings import authenticate, load_settings, save_settings, verify_csrf
import manual_refresh
import coast_feed, health, refresh_settings, solar_plan
import guest  # Register guest settings before including the settings router.
from runtime import ROOT, display_ip_allowed, guest_network_allowed
from fastapi.security import HTTPBasic, HTTPBasicCredentials
import os
from fastapi import Request

app = FastAPI(title="PaperHome", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def frame_protection(request: Request, call_next):
    """No PaperHome page may be shown inside another site's frame (clickjacking)."""
    response = await call_next(request)
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    policy = response.headers.get("Content-Security-Policy")
    if policy is None:
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    elif "frame-ancestors" not in policy:
        response.headers["Content-Security-Policy"] = policy.rstrip("; ") + "; frame-ancestors 'none'"
    return response

optional_basic = HTTPBasic(auto_error=False)

def display_access(request: Request, credentials: HTTPBasicCredentials | None = Depends(optional_basic)):
    if display_ip_allowed(request):
        return
    if credentials is not None:
        authenticate(credentials)
        return
    raise HTTPException(401, "Display access requires authorization", headers={"WWW-Authenticate":"Basic"})

def store_diagnostics(events):
    """Append events only when PAPERHOME_STORE_DIAGNOSTICS=1. No retention by default."""
    if os.getenv("PAPERHOME_STORE_DIAGNOSTICS") != "1":
        return
    from runtime import DIAGNOSTIC_LOG
    DIAGNOSTIC_LOG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(DIAGNOSTIC_LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a") as stream:
        for event in events:
            stream.write(event.replace("\n", " ").replace("\r", " ")[:4096] + "\n")


@app.get("/diagnostic")
def diagnostic(request: Request):
    # Legacy one-message-per-request client path. Clients from 0.4.19 drain only on 200 or 404.
    if not display_ip_allowed(request):
        raise HTTPException(403)
    from fastapi import Response
    store_diagnostics([request.query_params.get("event", "")])
    return Response(status_code=200)


@app.post("/diagnostic-batch")
async def diagnostic_batch(request: Request):
    """Batched diagnostics (client 0.4.19+): a JSON array of 1-24 timestamped log lines."""
    import json
    import re
    if not display_ip_allowed(request):
        raise HTTPException(403)
    body = await request.body()
    try:
        if not 0 < len(body) <= 350000:
            raise ValueError
        rows = json.loads(body)
        if (not isinstance(rows, list) or not 1 <= len(rows) <= 24 or not all(
                isinstance(r, str) and len(r) <= 4096 and re.match(r"^\d{4}-\d\d-\d\dT[\d:.]+Z v[\d.]+ ", r)
                for r in rows)):
            raise ValueError
    except (ValueError, RecursionError):
        raise HTTPException(400)
    from fastapi import Response
    store_diagnostics(rows)
    return Response(status_code=204)
app.include_router(manual_refresh.router)
app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")
OUTPUT = ROOT / "output"

@app.get("/", response_class=HTMLResponse)
def preview(_=Depends(authenticate)):
    return """
    <!DOCTYPE html>
    <html>
    <head>
      <meta name="viewport"
            content="width=device-width, initial-scale=1">
      <title>PaperHome Preview</title>
      <style>
        body {
          background: #e8e8e8;
          font-family: system-ui, sans-serif;
          text-align: center;
          margin: 20px;
        }
        h1 { margin-bottom: 5px; }
        p { color: #555; }
        button {
          padding: 12px 18px;
          border: 1px solid #555;
          background: white;
          border-radius: 8px;
          margin: 5px;
          cursor: pointer;
        }
        img {
          display: block;
          width: 100%;
          max-width: 650px;
          height: auto;
          margin: 20px auto;
          border: 8px solid #222;
          box-sizing: border-box;
          box-shadow: 0 8px 25px #0003;
        }
      </style>
    </head>
    <body>
      <h1>PaperHome</h1>
      <p>Samsung EM32DX · 1440 × 2560</p>
      <button onclick="show('1.png')">
        Home portrait
      </button>
      <button onclick="show('2.png')">Home landscape</button>
      <button onclick="show('3.png')">Guest landscape</button>
      <button onclick="show('4.png')">Guest portrait
      </button>
      <button onclick="show('original.png')">
        Original render
      </button>
      <button onclick="location.reload()">
        Reload
      </button>
      <img id="dashboard" src="/display/1.png">
      <script>
        function show(file) {
          document.getElementById('dashboard').src =
            '/display/' + file + '?v=' + Date.now();
        }
      </script>
    </body>
    </html>
    """

LAYOUTS = {
    "main-portrait": "1.png",
    "main-landscape": "2.png",
    "guest-portrait": "4.png",
    "guest-landscape": "3.png",
}


def current_layout(ip=None, prefs=None):
    if prefs is None:
        prefs = load_settings()
    layout = prefs.get("display_layout", "main-portrait")
    if ip and ip == manual_refresh.SECOND_DISPLAY:
        layout = prefs.get("second_display_layout", layout)
    if layout not in LAYOUTS:
        raise HTTPException(503, "Invalid display layout")
    return layout


def layout_response(prefs):
    panels = []
    for ip in manual_refresh.DISPLAYS:
        layout = current_layout(ip, prefs)
        panels.append(dict(name=prefs.get("panel_names",{}).get(ip,"Display "+str(len(panels)+1)), ip=ip, layout=layout, preview="/display/" + LAYOUTS[layout]))
    return {"layout": panels[0]["layout"], "panels": panels}


@app.get("/settings/api/display-layout")
def get_layout(_=Depends(authenticate)):
    return JSONResponse(layout_response(load_settings()), headers={"Cache-Control": "no-store"})


@app.post("/settings/api/display-layout")
def save_layout(body: dict, request: Request, _=Depends(authenticate)):
    verify_csrf(request)
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415, "JSON required")
    prefs = load_settings()
    layouts = body.get("layouts", [body.get("layout")])
    if not isinstance(layouts, list) or len(layouts) != (len(manual_refresh.DISPLAYS) if "layouts" in body else 1):
        raise HTTPException(400, "Choose a layout for each display")
    for layout in layouts:
        if not isinstance(layout, str) or layout not in LAYOUTS:
            raise HTTPException(400, "Choose a display layout")
        if not (OUTPUT / ("display" + LAYOUTS[layout])).is_file():
            raise HTTPException(409, "Render this layout before selecting it")
    changes = {"display_layout": layouts[0]}
    if "names" in body:
        names=body["names"]
        if (not isinstance(names,list) or len(names)!=len(manual_refresh.DISPLAYS)
            or not all(isinstance(n,str) and n.isprintable() and 1<=len(n.strip())<=40 for n in names)):
            raise HTTPException(400,"Enter a name of 1–40 characters for each display")
        changes["panel_names"]={ip:n.strip() for ip,n in zip(manual_refresh.DISPLAYS,names)}
    if manual_refresh.SECOND_DISPLAY:
        # Older settings clients only send the first layout.
        changes["second_display_layout"] = (layouts[1] if len(layouts) == 2 else
                                            current_layout(manual_refresh.SECOND_DISPLAY, prefs))
    save_settings(changes)
    return layout_response({**prefs, **changes})


@app.api_route("/display/selected.png", methods=["GET", "HEAD"], dependencies=[Depends(display_access)])
def selected_display(request: Request):
    layout = current_layout(request.client.host)
    response = display_file(LAYOUTS[layout])
    from monitor_overview import image_id
    identifier = image_id(Path(response.path))
    if request.client.host in manual_refresh.DISPLAYS and layout.endswith("-landscape"):
        # Panel mounted counterclockwise. Keep the source PNG upright for previews.
        from io import BytesIO
        from PIL import Image
        from fastapi import Response

        output = BytesIO()
        with Image.open(response.path) as image:
            image.transpose(Image.Transpose.ROTATE_270).save(output, "PNG", compress_level=3)
        response = Response(output.getvalue(), media_type="image/png")
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-PaperHome-Layout"] = layout
    response.headers["X-PaperHome-Image"] = identifier
    if request.query_params.get("schedule")=="1":
        from datetime import datetime
        import json
        try:
            slots=solar_plan.plan(solar_plan.config(),datetime.now(solar_plan.TZ))
            response.headers["X-PaperHome-Wakes"]=json.dumps(slots,separators=(',',':'))
        except Exception:
            import logging
            logging.exception("Could not calculate wake plan, retaining device cache")
    response.headers["Access-Control-Expose-Headers"] = "Date, Age, X-PaperHome-Image, X-PaperHome-Layout, X-PaperHome-Wakes"
    return response


@app.get("/display/{filename}")
def display(filename: str, request: Request,
            credentials: HTTPBasicCredentials | None = Depends(optional_basic)):
    # Guest images may optionally be opened from the configured guest network.
    if not (filename in ("3.png", "4.png") and guest_network_allowed(request)):
        display_access(request, credentials)
    return display_file(filename)


def display_file(filename: str):
    files = {
        "1.png": "display1.png",
        "2.png": "display2.png",
        "3.png": "display3.png",
        "4.png": "display4.png",
        "original.png": "original.png"
    }

    if filename not in files:
        raise HTTPException(status_code=404)

    path = OUTPUT / files[filename]

    if not path.is_file():
        raise HTTPException(status_code=404)

    return FileResponse(
        path,
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"}
    )

@app.get("/health")
def health():
    return {
        "status": "ok",
        "display1_ready": (OUTPUT / "display1.png").exists()
    }

from settings import router as settings_router
app.include_router(settings_router)

from google_calendar import router as google_router
app.include_router(google_router)

from appearance import router as appearance_router
app.include_router(appearance_router)
