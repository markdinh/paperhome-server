from runtime import BASE
from pathlib import Path
from fastapi.responses import JSONResponse

from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from settings import authenticate, load_settings, save_settings, verify_csrf
import manual_refresh
import coast_feed, health, refresh_settings, solar_plan
import guest  # Register guest settings before including the settings router.
from runtime import display_ip_allowed
from fastapi.security import HTTPBasic, HTTPBasicCredentials
import os
from fastapi import Request

app = FastAPI(title="PaperHome", docs_url=None, redoc_url=None, openapi_url=None)

optional_basic = HTTPBasic(auto_error=False)

def display_access(request: Request, credentials: HTTPBasicCredentials | None = Depends(optional_basic)):
    if display_ip_allowed(request):
        return
    if credentials is not None:
        authenticate(credentials)
        return
    raise HTTPException(401, "Display access requires authorization", headers={"WWW-Authenticate":"Basic"})

@app.get("/diagnostic", status_code=204)
def diagnostic(request: Request):
    # No query-string logging or telemetry retention by default.
    if not display_ip_allowed(request):
        raise HTTPException(403)
    from fastapi import Response
    if os.getenv("PAPERHOME_STORE_DIAGNOSTICS") == "1":
        from runtime import DIAGNOSTIC_LOG
        event = request.query_params.get("event", "").replace("\n", " ").replace("\r", " ")[:4096]
        DIAGNOSTIC_LOG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(DIAGNOSTIC_LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as stream:
            stream.write(event + "\n")
    return Response(status_code=204)
app.include_router(manual_refresh.router)
app.mount("/assets", StaticFiles(directory=str(BASE/"assets")), name="assets")
OUTPUT = BASE/"output"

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


def current_layout():
    layout = load_settings().get("display_layout", "main-portrait")
    if layout not in LAYOUTS:
        raise HTTPException(503, "Invalid display layout")
    return layout


@app.get("/settings/api/display-layout")
def get_layout(_=Depends(authenticate)):
    return JSONResponse({"layout": current_layout()}, headers={"Cache-Control": "no-store"})


@app.post("/settings/api/display-layout")
def save_layout(body: dict, request: Request, _=Depends(authenticate)):
    verify_csrf(request)
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415, "JSON required")
    layout = body.get("layout")
    if not isinstance(layout, str) or layout not in LAYOUTS:
        raise HTTPException(400, "Choose a display layout")
    if not (OUTPUT / ("display" + LAYOUTS[layout])).is_file():
        raise HTTPException(409, "Render this layout before selecting it")
    save_settings({"display_layout": layout})
    return {"layout": layout}


@app.api_route("/display/selected.png", methods=["GET", "HEAD"], dependencies=[Depends(display_access)])
def selected_display(request: Request):
    layout = current_layout()
    response = display(LAYOUTS[layout], request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-PaperHome-Layout"] = layout
    if request.query_params.get("schedule")=="1":
        from datetime import datetime
        import json
        try:
            slots=solar_plan.plan(solar_plan.config(),datetime.now(solar_plan.TZ))
            response.headers["X-PaperHome-Wakes"]=json.dumps(slots,separators=(',',':'))
        except Exception:
            import logging
            logging.exception("Could not calculate wake plan, retaining device cache")
    response.headers["Access-Control-Expose-Headers"] = "Date, Age, X-PaperHome-Layout, X-PaperHome-Wakes"
    return response


@app.get("/display/{filename}", dependencies=[Depends(display_access)])
def display(filename: str, request: Request):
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
