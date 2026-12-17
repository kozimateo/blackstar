"""Black Star desktop. No remote listener, privileged bridge or startup task."""
import os, sys, socket, threading, time, urllib.request, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0,str(ROOT))
DATA = Path(os.environ["LOCALAPPDATA"]) / "Black Star" / "data"
DATA.mkdir(parents=True,exist_ok=True)
os.environ.update(SUITE_DATA=str(DATA),DATABASE_URL="sqlite:///"+(DATA/"suite.db").as_posix(),SUITE_EGRESS="direct")
from core.db import init_db
from web.app import app
from fastapi.responses import PlainTextResponse
import uvicorn
import webview

sock=socket.socket()
sock.bind(("127.0.0.1",0))
host="127.0.0.1:%s"%sock.getsockname()[1]
url="http://"+host

@app.middleware("http")
async def local(request,call_next):
    h=request.headers
    if h.get("host")!=host or h.get("origin",url)!=url or h.get("sec-fetch-site","none") not in ("none","same-origin"):
        return PlainTextResponse("Blocked",403)
    result=await call_next(request)
    result.headers["Permissions-Policy"]="camera=(self), microphone=(self), geolocation=(self)"
    return result

init_db()
server=uvicorn.Server(uvicorn.Config(app,log_config=None,access_log=False,proxy_headers=False,ws="none"))
worker=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
worker.start()
for _ in range(600):
    if server.started:break
    if not worker.is_alive():raise RuntimeError("Server stopped")
    time.sleep(.05)
else:raise TimeoutError("Local server failed to start")
test="--test" in sys.argv
if test:
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for route in ["/","/static/halo11.png","/static/halo11.json"]+["/tools/link-check","/tools/scam-radar","/tools/company","/tools/money-finder","/tools/privacy-check","/tools/rental-check","/tools/plot-watch","/tools/cams","/tools/street-hud","/tools/road-radar","/tools/watch","/tools/geo-truth","/tools/watchdog","/tools/fair-price","/tools/copy-paste","/tools/promises","/tools/mirror-gap","/tools/elections","/tools/profit-shift","/tools/property","/tools/plumes","/tools/double-dip","/tools/risk","/tools/citizen-check","/tools/place","/tools/infra","/tools/media","/tools/courts","/tools/crypto","/tools/image-lab","/tools/sky-sweep"]:
        with client.open(url+route,timeout=20) as r:
            assert r.status==200 and len(r.read())>100,route
        print("PASS",route,flush=True)
    try:client.open(urllib.request.Request(url,headers={"Origin":"https://example.org"}))
    except urllib.error.HTTPError as error:assert error.code==403
    else:raise AssertionError("Origin check failed")
window=webview.create_window("Black Star",url,width=1200,height=800,min_size=(720,540),background_color="#090909")
ok=threading.Event()
def smoke():
    try:
        for i in range(50):
            time.sleep(.4)
            if window.evaluate_js("document.querySelector('#bs-halo img')?.naturalWidth === 4096 && document.querySelectorAll('#tools a.card').length === 31"):
                window.evaluate_js("document.querySelector('#bs-halo').click()")
                if window.evaluate_js("!!document.querySelector('.bs-pal.open')"):ok.set()
                break
    finally:window.destroy()
try:
    webview.start(smoke if test else None,gui="edgechromium",private_mode=True)
finally:
    server.should_exit=True
    worker.join(5)
if test and not ok.is_set():raise RuntimeError("Desktop UI check failed")
