"""Street HUD and Road Radar: live vehicle detection and speed from the visitor's own camera.
Everything runs in the visitor's browser (onnxruntime-web + a YOLO11n model served from /static). No frame, image or
result is ever sent to the server, so nothing can be stored. People are never identified: they are pixelated on screen,
and nothing reads number plates or recognises faces."""
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from products.shield.common import PAGES as SHIELD_PAGES

router = APIRouter()
PAGES = Path(__file__).parent / "pages"
# 'wasm-unsafe-eval' lets the browser compile the detector's WebAssembly; camera=(self) lets this page (only) ask for it.
STREET_CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
              "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; connect-src 'self'; media-src 'self' blob:; "
              "worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def _page(mode):
    html = (PAGES / "street.html").read_text().replace("{{nav}}", (SHIELD_PAGES / "_nav.html").read_text())
    html = html.replace("{{mode}}", mode)
    r = HTMLResponse(html)
    r.headers["Content-Security-Policy"] = STREET_CSP
    r.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
    return r


@router.get("/tools/street-hud")
def street_hud():
    return _page("hud")


@router.get("/tools/road-radar")
def road_radar():
    return _page("radar")
