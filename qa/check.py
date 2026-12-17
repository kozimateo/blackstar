from pathlib import Path
import shutil,json
targets=[]
for slug,files in json.loads(Path("qa/manifest.json").read_text()).items():
    root=Path("/tmp/standalones")/slug
    for path,src in files.items():
        dest=root/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        if src=="@empty":dest.write_text("# Black Star\n")
        else:shutil.copyfile(src,dest)
    targets.append((slug,root))
"""Run with Playwright and Chromium installed. Uses synthetic inputs."""
import base64, os, sys, time, subprocess, urllib.request, json, traceback
from pathlib import Path
from playwright.sync_api import sync_playwright
from io import BytesIO
from PIL import Image

def verify(browser, slug, root):
    base="http://127.0.0.1:8090"
    env=dict(os.environ,PYTHONUTF8="1",PYTHONUNBUFFERED="1")
    log=root/"server.log"
    with log.open("w") as out:
        proc=subprocess.Popen([sys.executable,"run.py"],cwd=root,stdout=out,stderr=out,env=env)
    try:
        for i in range(100):
            if proc.poll() is not None: raise RuntimeError("launch failed")
            try:
                urllib.request.urlopen(base,timeout=1).close()
                break
            except Exception:time.sleep(.12)
        page=browser.new_page(viewport={"width":1160,"height":740})
        page.set_default_timeout(5000)
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(base+"/") or r.request.url.startswith("https://tile.openstreetmap.org/") else r.abort())
        assert page.goto(base).ok
        page.locator("h1").first.wait_for()
        def api(path,body=None):
            data=None if body is None else json.dumps(body).encode()
            return page.request.fetch(base+path,method="POST" if data else "GET",data=data,headers={"Content-Type":"application/json"})
        if slug=="privacy-check":
            page.locator("#list input").first.check()
            page.locator("#reset").click()
            assert not page.locator("#list input").first.is_checked()
        if slug=="bar":
            page.click("#expand")
            assert page.is_visible("#details")
        if slug=="review":
            page.click("#new")
            page.click("#yes")
            assert page.is_disabled("#yes")
        if slug=="frame-diff":
            old=page.inner_text("#result")
            page.click("#advance")
            assert old!=page.inner_text("#result")
        if slug=="scam-radar":
            assert api("/api/scam",{"text":"Urgent: send a gift card now to claim your prize.","check_links":False}).ok
            page.fill("#t","Urgent! Send a gift card to claim your prize.")
            page.click("#f button.primary")
            page.locator("#out").wait_for()
        if slug=="link-check":
            assert api("/api/check",{"url":"http://127.0.0.1/"}).status==400
            page.fill("#u","https://example.org")
        if slug=="rental-check":
            assert api("/api/rental/check",{"url":"http://127.0.0.1/"}).status==400
            page.fill("#u","https://example.org/listing")
        if slug=="company":
            assert api("/api/company/987654").status==404
            page.fill("#q","Example Industries")
        if slug=="money-finder":
            assert len(api("/api/money/sources").json()["states"])>=50
            page.select_option("#state","CA")
        if slug=="plot-watch":
            assert api("/api/plots").status==401
            token=log.read_text().split("Local reviewer key: ")[1].split()[0]
            page.fill("#secret",token)
            page.click("#unlock button")
            page.wait_for_selector("#unlock",state="hidden")
            shape={"type":"Polygon","coordinates":[[[23.7,38],[23.708,38],[23.708,38.006],[23.7,38]]]}
            r=api("/api/plots",{"name":"Sample parcel","geojson":shape})
            assert r.ok,r.text()
            assert len(api("/api/plots").json())==1
            page.evaluate("map.setView([38.003,23.704],15,{animate:false});load()")
            page.wait_for_selector("[data-del]")
        page.wait_for_timeout(2200)
        page.evaluate("window.scrollTo(0,0)")
        img=Image.open(BytesIO(page.screenshot())).convert("RGB")
        buf=BytesIO()
        img.save(buf,format="WEBP",quality=86)
        encoded=base64.b64encode(buf.getvalue()).decode()
        for i in range(0,len(encoded),4000):
            print("SHOT",slug,encoded[i:i+4000])
        page.set_viewport_size({"width":390,"height":844})
        page.wait_for_timeout(300)
        print("WIDTH",slug,page.evaluate("document.documentElement.scrollWidth"))
        assert page.evaluate("document.documentElement.scrollWidth")<=390
        assert not errors,errors
        print("PASS",slug)
        page.close()
    except Exception:
        print("FAIL",slug)
        traceback.print_exc()
        print("\n".join(x for x in log.read_text().splitlines() if "reviewer key" not in x)[-1100:])
        return False
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        log.unlink(missing_ok=True)
    return True

with sync_playwright() as pw:
    browser=pw.chromium.launch()
    results=[verify(browser,s,sroot) for s,sroot in targets]
    browser.close()
    assert all(results)
