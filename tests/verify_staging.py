"""Check the encrypted Pages preview without exposing its decryption key to CI."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from urllib.request import urlopen
import re

ORIGIN = "https://32cf2f2a.blackstar-review-f6dbdf.pages.dev"
PAGES = {
    "/tools/link-check": "88066508e6369ac0b01cf8ede5246ef4",
    "/tools/scam-radar": "ba5cd8a4db2118d327887ba833ee3dfe",
    "/tools/company": "063bc09652eed54d86021bef87e3e83e",
    "/tools/money-finder": "b32a1bb180b0faf009ee9fc8764cd680",
    "/tools/privacy-check": "bbdc56ba33958f5205e4d83c584db243",
    "/tools/rental-check": "21dd1ca8fc70b69a8dc683907ae9697b",
    "/tools/plot-watch": "f02bf344a18251713663439c400e92d3",
    "/tools/sky-sweep": "34660f2573a6f47dd9dc288353978ffa",
    "/tools/street-hud": "989226d4a1c46e4cfe95cc109262cdf2",
    "/tools/road-radar": "d1f4993c3e97288b369ebfcd37952ad4",
    "/tools/cams": "dee128edb5be724f669fbde1373f7b9d",
    "/tools/watch": "f8157ce805b68593371ffd3e69799bfe",
    "/tools/geo-truth": "d782f229a146afe72d7a116dd13e120b",
    "/tools/watchdog": "e9c6b3c29134a238b939988be903c9fe",
    "/tools/fair-price": "df92d846b47b8d008e6cd7332728c6a8",
    "/tools/copy-paste": "83ceb24010ee986b248ba0467c9efd91",
    "/tools/promises": "1a6f29cbda4af196102ced178cb4d59e",
    "/tools/mirror-gap": "5d1096ca52ffcfcf283e0542bc8415c6",
    "/tools/elections": "63f21217ad5c398f37d57d7fb721df77",
    "/tools/profit-shift": "9d166c01dceeb125b9d53bc09b612742",
    "/tools/property": "85aeb68b9fbabde8678bac8b58397f41",
    "/tools/plumes": "15488049f107596779731ac09153967b",
    "/tools/double-dip": "cc8281dcf7a312975fccdbff8f0a120f",
    "/tools/risk": "8a75e46df321b63fc64b8f6919465df7",
    "/tools/citizen-check": "b680073fd57f79a078d4ab67fac41de9",
    "/tools/infra": "8b86e63ae5bdb8f74d6d2321a0c748a4",
    "/tools/media": "10abae0e0770ebb288095a10f522df09",
    "/tools/courts": "e7253863a06459667ee5893a15a28aa7",
    "/tools/crypto": "2e8d483ed5f28fb055e919a66114b0c9",
    "/tools/image-lab": "bce13258896852a0b2f44d2935a09270",
    "/tools/place": "729ed64d5660d45ded35b3432cfd6960",
    "/": "ff0ce3f4529cd7c485b50317adfe482b",
    "/hub/": "7f7e8d7e9af8b3462aae53bfed2aefcb",
    "/static/labs/bar/": "c042b8f1cc7e5475d0adfd05f3598118",
    "/static/labs/frame-diff/": "8c6c874163f0b391074e52acd37049dc",
    "/static/labs/review/": "c085e04ffa45a521b372713832d30e13"
}


from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page()
    response = page.goto(ORIGIN + "/", wait_until="domcontentloaded")
    print(response.status, page.title(), page.locator("body").inner_text()[:250])
    print("Server", response.headers.get("server"), response.headers.get("cf-mitigated"))
    assert response.status == 200
    assert "original private preview link" in page.locator("body").inner_text()
    for route, expected in PAGES.items():
        result = page.evaluate("""async path=>{
          const res=await fetch(path);
          const data=await res.arrayBuffer();
          const hash=await crypto.subtle.digest("SHA-256",data);
          return [res.status, Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,"0")).join("").slice(0,32),res.headers.get("x-robots-tag")];
        }""", route)
        print(route, result)
        assert result[0]==200 and result[1]==expected and "noindex" in (result[2] or "")
    browser.close()
