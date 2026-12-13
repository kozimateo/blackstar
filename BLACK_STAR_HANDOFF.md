# Black Star — handoff for the website chat

**Goal:** one website, **Black Star**, on Kozi's own domain, with every tool from this suite working in it, in the
visual style designed in this chat. The tools are already built and tested; this chat's job is the look, the home
page, navigation and branding. Keep the tools' logic and APIs as they are.

## What the code is
- `suite.zip` → one Python app (FastAPI). Every page is a plain HTML file with a little vanilla JavaScript that calls
  JSON APIs under `/api/...`. No React, no build step.
- **One shared stylesheet:** `web/static/suite.css`. Colours, fonts and radius are CSS variables at the top
  (`--bg`, `--surface`, `--line`, `--text`, `--muted`, `--accent`, `--font`, …). Changing them restyles every tool.
- **One shared top bar:** `products/shield/pages/_nav.html`. Every page includes it with `{{nav}}`. The brand text is
  "Search" today → change it to **Black Star** there.
- **Home page (front door):** `products/osint/pages/home.html` (search box, live numbers, tool cards).
- Shared JS helpers: `web/static/wd.js` (`$`, `esc`, `num`, `eur`, `getJSON`, `table`).
- Page files: `products/shield/pages/` (everyday checks, Watch, Cam Monitor, Geo-Truth, Plot Watch, Power Map),
  `products/watchdog/pages/`, `products/osint/pages/`, `web/pages/` (review desk).

## Pages (all live in the same site)
| Group | Pages |
|---|---|
| Front door | `/` (search + numbers), `/search`, `/cases`, `/cases/{id}`, `/methods`, `/corrections`, `/leads` (journalists) |
| Everyday checks | `/tools`, `/tools/link-check`, `/tools/scam-radar`, `/tools/company`, `/tools/money-finder`, `/tools/privacy-check`, `/tools/rental-check` |
| Watch | `/tools/watch`, `/tools/cams`, `/tools/geo-truth`, `/tools/plot-watch`, `/tools/place` |
| Watchdog | `/tools/watchdog`, `/tools/fair-price`, `/tools/copy-paste`, `/tools/promises`, `/tools/mirror-gap`, `/tools/elections`, `/tools/profit-shift`, `/tools/property`, `/tools/plumes`, `/tools/double-dip`, `/tools/risk`, `/tools/citizen-check` |
| OSINT | `/tools/infra`, `/tools/media`, `/tools/courts`, `/tools/crypto`, `/tools/image-lab` |
| Private (login) | `/review` (review desk), `/power` (Power Map, hidden from the public until the lawyer's OK) |

## How to restyle safely
1. Put the new style into the variables and base rules of `web/static/suite.css` (keep class names: `card`, `row`,
   `primary`, `muted`, `faint`, `mono`, `hi`, `header.top`, `big-search`).
2. Rebrand `_nav.html` and `home.html` as Black Star. Keep every link target the same.
3. Don't rename `/api/...` routes or the element ids the page scripts use (`#out`, `#cl`, `#sats`, …).
4. Check desktop (1366 px) and mobile (390 px). The nav must stay one scrolling row on mobile.
5. Run the tests: `pip install -r requirements-dev.txt && python -m pytest -q` (203 pass today).

Run it locally: `python -m cli init-db && python -m cli synth && python -m cli serve` → http://127.0.0.1:8090/

## Putting it on the domain
1. At the domain registrar: add an **A record** for the domain (and `www`) pointing to the Oracle VM's public IP.
2. On the VM (from Oracle Cloud Shell): unzip, `sudo bash deploy/install-base.sh`, then `install-watch.sh`,
   `install-watchdog.sh`, `install-osint.sh`.
3. Kozi edits `/opt/suite/.env` himself: `DOMAIN=his-domain` (+ any optional keys), then runs `install-base.sh`
   again. Caddy gets the HTTPS certificate on its own. Never ask him to paste keys or passwords in chat.

## Rules that must survive the redesign
- Public, official data only; no tracking of private people; no face or plate recognition.
- Named people stay hidden from the public until the lawyer's review (`POWER_PUBLIC` off).
- Every result keeps its sources and its "innocent explanations"; flags are leads, not accusations.
- Tools never store what visitors check (links, images, wallets, places).
- Our own name and branding only: no other company's name, logo or images. Do a quick trademark check on
  "Black Star" before launch (several companies use the name).

Full status, results and open items: `PROGRESS.md`. Module guides: `docs/modules/`.
