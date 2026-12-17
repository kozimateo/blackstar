import urllib.request
from playwright.sync_api import sync_playwright

base = "http://127.0.0.1:8090"
paths = ["/tools/link-check","/tools/scam-radar","/tools/money-finder","/tools/privacy-check","/tools/company","/tools/rental-check","/tools/plot-watch","/tools/sky-sweep","/tools/street-hud","/tools/road-radar","/tools/cams","/tools/watch","/tools/geo-truth","/tools/watchdog","/tools/fair-price","/tools/copy-paste","/tools/promises","/tools/mirror-gap","/tools/elections","/tools/profit-shift","/tools/property","/tools/plumes","/tools/double-dip","/tools/risk","/tools/citizen-check","/tools/infra","/tools/media","/tools/courts","/tools/crypto","/tools/image-lab","/tools/place","/static/labs/bar/index.html","/static/labs/frame-diff/index.html","/static/labs/review/index.html","/hub/"]
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for width in (1280, 390):
        page = browser.new_page(viewport={"width": width, "height": 850})
        page.set_default_timeout(10000)
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
        errors = []
        page.on("pageerror", lambda e: errors.append((page.url, str(e)[:200])))
        page.add_init_script("""window.SpeechRecognition = class {
            start(){setTimeout(()=>{this.onresult({results:[[{transcript:'Sky Dive'}]]});this.onend()},25)}
            abort(){}
        }""")
        assert page.goto(base).ok
        page.wait_for_function("document.querySelector('#bs-halo img')?.naturalWidth === 4096")
        if width == 1280:
            page.locator("#bs-halo").click()
            page.locator("#bs-halo canvas").wait_for(state="visible")
            page.wait_for_function("document.querySelector('#bs-halo canvas').getContext('2d').getImageData(0,0,320,320).data.some((v,i)=>i%4===3 && v>0)")
            page.locator("#bs-halo img").wait_for(state="visible")
            page.keyboard.press("Escape")
            page.locator("#bs-halo canvas").wait_for(state="visible")
            page.locator("#bs-halo img").wait_for(state="visible")
        page.locator("#bs-halo").click()
        page.locator(".halo-actions button").first.click()
        page.locator(".bs-pal").wait_for(state="hidden")
        assert page.locator("#sky-dive button").first.evaluate("b=>b===document.activeElement")
        page.locator("#bs-halo").click()
        page.locator(".halo-actions a").click()
        assert not page.locator(".bs-pal").is_visible()
        pet = page.locator("#bs-halo")
        box0 = pet.bounding_box()
        page.mouse.move(box0["x"]+24, box0["y"]+24)
        page.mouse.down()
        page.mouse.move(box0["x"]-65, box0["y"]-55, steps=6)
        page.mouse.up()
        assert pet.bounding_box()["x"] < box0["x"]-45
        assert not page.locator(".bs-pal").is_visible()
        pet.click()
        page.locator(".bs-pal input").fill("privacy check")
        page.keyboard.press("Enter")
        page.wait_for_url(base + "/tools/privacy-check")
        box = page.locator("#list input").first
        box.check()
        assert box.is_checked()
        page.locator("#reset").click()
        assert not box.is_checked()
        page.goto(base)
        page.locator("#sky-dive button", has_text="Lab").click()
        assert page.locator("#sky-dive nav a").count() == 3
        for path in paths:
            print(width, path, flush=True)
            assert page.goto(base + path, wait_until="domcontentloaded").ok
            page.locator("#bs-halo").wait_for()
            if path in ["/tools/company","/tools/privacy-check","/tools/elections","/tools/rental-check"]:
                assert page.locator("main > figure.th").count() == 0
            if path.startswith("/tools/") and path not in ["/tools/sky-sweep","/tools/watch","/tools/place"]:
                assert page.locator(".bs-diagram").count() == 0
            if path in ["/tools/sky-sweep","/tools/watch","/tools/place"]:
                diagram = page.locator(".bs-diagram")
                diagram.wait_for()
                image = diagram.locator("img")
                assert image.evaluate("el => el.naturalWidth === 720")
                assert image.get_attribute("src").endswith(path.split("/")[-1] + ".svg")
                button = diagram.locator("button")
                initial = image.is_visible()
                button.click()
                assert image.is_visible() != initial
                button.click()
                assert image.is_visible() == initial
            if "/review/" in path:
                page.locator("#new").click()
                page.locator("#yes").click()
                assert page.locator("#yes").is_disabled()
            if "/bar/" in path:
                page.locator("#expand").click()
                assert page.locator("#details").is_visible()
            if "/frame-diff/" in path:
                before = page.locator("#result").inner_text()
                page.locator("#advance").click()
                assert page.locator("#result").inner_text() != before
        assert not errors, errors
        page.close()
    browser.close()
