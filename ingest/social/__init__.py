"""M9 Social Watch: official public accounts of people in Power Map only.

Accounts come from Wikidata (X P2002, Facebook P2013, Instagram P2003, TikTok P7085, YouTube P2397, Telegram P3789,
Bluesky P12361, Mastodon P4033) as *candidates*; a reviewer confirms each one before anything is fetched.
Official routes only: Bluesky public AppView (open), YouTube Data API (YOUTUBE_API_KEY), Meta Ad Library
(META_AD_LIBRARY_TOKEN), Telegram public channels via the official API (TELEGRAM_API_ID/HASH + session). X only with a
paid key (X_BEARER_TOKEN). Followers and commenters are never stored, only totals."""
import hashlib
import logging
import re
from datetime import datetime, timezone

from core import config
from core.models import AdRecord, Entity, Identifier, SocialAccount, SocialPost
from ingest.http import client, get

log = logging.getLogger("ingest.social")
SPARQL = "https://query.wikidata.org/sparql"
PROPS = {"P2002": "x", "P2013": "facebook", "P2003": "instagram", "P7085": "tiktok", "P2397": "youtube",
         "P3789": "telegram", "P12361": "bluesky", "P4033": "mastodon"}
BSKY = "https://public.api.bsky.app/xrpc"
URL_RE = re.compile(r"https?://\S+")


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def discover(session, transport=None, batch=200):
    """Candidate accounts for every person in Power Map with a Wikidata id."""
    rows = session.query(Identifier.value, Identifier.entity_id).filter(Identifier.scheme == "wikidata") \
        .join(Entity, Entity.id == Identifier.entity_id).filter(Entity.kind == "person").all()
    qids = {q: e for q, e in rows}
    n = 0
    keys = list(qids)
    with client(transport, timeout=120, headers={"Accept": "application/sparql-results+json"}) as c:
        for i in range(0, len(keys), batch):
            vals = " ".join(f"wd:{q}" for q in keys[i:i + batch])
            props = " ".join(f"wdt:{p}" for p in PROPS)
            q = f"SELECT ?p ?prop ?h WHERE {{ VALUES ?p {{ {vals} }} VALUES ?prop {{ {props} }} ?p ?prop ?h . }}"
            for b in get(c, SPARQL, params={"query": q}).json()["results"]["bindings"]:
                qid = b["p"]["value"].rsplit("/", 1)[-1]
                plat = PROPS[b["prop"]["value"].rsplit("/", 1)[-1]]
                h = b["h"]["value"].strip()
                if not session.query(SocialAccount).filter_by(platform=plat, handle=h).first():
                    session.add(SocialAccount(person_id=qids[qid], platform=plat, handle=h, status="candidate", source="wikidata"))
                    n += 1
            session.flush()
    return n


def confirm(session, account_id, reviewer):
    a = session.get(SocialAccount, account_id)
    a.status, a.confirmed_by = "confirmed", reviewer
    session.flush()
    return a


def _post(session, acct, pid, at, text, url, eng, links=None, media=None):
    p = session.query(SocialPost).filter_by(account_id=acct.id, post_id=pid).first()
    if p is None:
        p = SocialPost(account_id=acct.id, post_id=pid, at=at, text=text, url=url,
                       links=links if links is not None else URL_RE.findall(text or "")[:20], media_hashes=media, engagement=[])
        session.add(p)
    p.engagement = (p.engagement or []) + [[now().isoformat(timespec="minutes"), eng]]
    return p


def fetch_bluesky(session, acct, transport=None, limit=50):
    with client(transport, timeout=30) as c:
        prof = get(c, f"{BSKY}/app.bsky.actor.getProfile", params={"actor": acct.handle}).json()
        feed = get(c, f"{BSKY}/app.bsky.feed.getAuthorFeed", params={"actor": acct.handle, "limit": limit,
                                                                      "filter": "posts_no_replies"}).json()
    acct.followers = (acct.followers or []) + [[now().date().isoformat(), prof.get("followersCount")]]
    n = 0
    for item in feed.get("feed", []):
        post = item["post"]
        if post.get("author", {}).get("did") != prof.get("did"):
            continue  # reposts of others are not their own words
        rec = post.get("record", {})
        rkey = post["uri"].rsplit("/", 1)[-1]
        at = datetime.fromisoformat(rec.get("createdAt", "").replace("Z", "+00:00")).replace(tzinfo=None) if rec.get("createdAt") else None
        _post(session, acct, post["uri"], at, rec.get("text"), f"https://bsky.app/profile/{acct.handle}/post/{rkey}",
              {"likes": post.get("likeCount"), "reposts": post.get("repostCount"), "replies": post.get("replyCount")})
        n += 1
    acct.last_fetch = now()
    session.flush()
    return n


def fetch_youtube(session, acct, transport=None, limit=25):
    if not config.has("YOUTUBE_API_KEY"):
        log.info("youtube skipped: YOUTUBE_API_KEY not set")
        return 0
    key = config.get("YOUTUBE_API_KEY")
    with client(transport, timeout=30) as c:
        ch = get(c, "https://www.googleapis.com/youtube/v3/channels",
                 params={"part": "contentDetails,statistics", "id": acct.handle, "key": key}).json()["items"][0]
        acct.followers = (acct.followers or []) + [[now().date().isoformat(), int(ch["statistics"].get("subscriberCount") or 0)]]
        up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        items = get(c, "https://www.googleapis.com/youtube/v3/playlistItems",
                    params={"part": "snippet", "playlistId": up, "maxResults": limit, "key": key}).json().get("items", [])
        ids = [i["snippet"]["resourceId"]["videoId"] for i in items]
        stats = {v["id"]: v["statistics"] for v in get(c, "https://www.googleapis.com/youtube/v3/videos",
                                                        params={"part": "statistics", "id": ",".join(ids), "key": key}).json().get("items", [])} if ids else {}
    for i in items:
        sn = i["snippet"]
        vid = sn["resourceId"]["videoId"]
        st = stats.get(vid, {})
        _post(session, acct, vid, datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00")).replace(tzinfo=None),
              f"{sn.get('title', '')}\n{sn.get('description', '')}", f"https://www.youtube.com/watch?v={vid}",
              {"views": int(st.get("viewCount") or 0), "likes": int(st.get("likeCount") or 0), "replies": int(st.get("commentCount") or 0)},
              media=[hashlib.sha256((sn.get("thumbnails", {}).get("high", {}).get("url") or vid).encode()).hexdigest()[:16]])
    acct.last_fetch = now()
    session.flush()
    return len(items)


def fetch_telegram(session, acct, limit=50):
    """Public channel posts via the official MTProto API (Telethon). Needs TELEGRAM_API_ID, TELEGRAM_API_HASH and a
    session file Kozi creates once on the server (`python -m ingest.social telegram-login`)."""
    if not (config.has("TELEGRAM_API_ID") and config.has("TELEGRAM_API_HASH")):
        log.info("telegram skipped: TELEGRAM_API_ID/HASH not set")
        return 0
    try:
        from telethon.sync import TelegramClient
    except ImportError:
        log.info("telegram skipped: telethon not installed")
        return 0
    path = str(config.DATA_DIR / "telegram.session")
    n = 0
    with TelegramClient(path, int(config.get("TELEGRAM_API_ID")), config.get("TELEGRAM_API_HASH")) as tg:
        ent = tg.get_entity(acct.handle)
        if not getattr(ent, "broadcast", False):
            log.info("telegram %s is not a public channel: skipped", acct.handle)
            return 0
        for m in tg.iter_messages(ent, limit=limit):
            _post(session, acct, str(m.id), m.date.replace(tzinfo=None), m.message, f"https://t.me/{acct.handle}/{m.id}",
                  {"views": m.views, "forwards": m.forwards})
            n += 1
    acct.last_fetch = now()
    session.flush()
    return n


def fetch_meta_ads(session, country="GR", search_terms=None, page_ids=None, transport=None, max_pages=5):
    """Meta Ad Library (political and issue ads). Who paid ('bylines'), spend and impressions ranges, dates."""
    if not config.has("META_AD_LIBRARY_TOKEN"):
        log.info("meta ads skipped: META_AD_LIBRARY_TOKEN not set")
        return 0
    params = {"access_token": config.get("META_AD_LIBRARY_TOKEN"), "ad_type": "POLITICAL_AND_ISSUE_ADS",
              "ad_reached_countries": f'["{country}"]', "limit": 100,
              "fields": "id,page_id,page_name,bylines,ad_delivery_start_time,ad_delivery_stop_time,spend,impressions,currency,"
                        "ad_creative_bodies,ad_snapshot_url"}
    if page_ids:
        params["search_page_ids"] = ",".join(page_ids)
    if search_terms:
        params["search_terms"] = search_terms
    pages = {a.handle: a.person_id for a in session.query(SocialAccount).filter_by(platform="facebook", status="confirmed")}
    url, n = "https://graph.facebook.com/v21.0/ads_archive", 0
    with client(transport, timeout=60) as c:
        for _ in range(max_pages):
            j = get(c, url, params=params).json()
            for ad in j.get("data", []):
                key = f"meta:{ad['id']}"
                if session.query(AdRecord).filter_by(source_key=key).first():
                    continue
                sp, im = ad.get("spend") or {}, ad.get("impressions") or {}
                session.add(AdRecord(source_key=key, platform="meta", page_name=ad.get("page_name"),
                                     person_id=pages.get(ad.get("page_id")) or pages.get(ad.get("page_name")),
                                     payer_name=ad.get("bylines"), start=_d(ad.get("ad_delivery_start_time")),
                                     end=_d(ad.get("ad_delivery_stop_time")), spend_min=_f(sp.get("lower_bound")),
                                     spend_max=_f(sp.get("upper_bound")), impressions_min=_f(im.get("lower_bound")),
                                     impressions_max=_f(im.get("upper_bound")), currency=ad.get("currency"), country=country,
                                     text=" | ".join(ad.get("ad_creative_bodies") or [])[:5000], url=ad.get("ad_snapshot_url")))
                n += 1
            nxt = (j.get("paging") or {}).get("next")
            if not nxt:
                break
            url, params = nxt, None
    session.flush()
    return n


def _d(s):
    try:
        return datetime.fromisoformat(s[:10]).date() if s else None
    except ValueError:
        return None


def _f(x):
    try:
        return float(x) if x is not None else None
    except ValueError:
        return None


FETCH = {"bluesky": fetch_bluesky, "youtube": fetch_youtube}


def fetch_all(session, transport=None):
    out = {}
    for a in session.query(SocialAccount).filter_by(status="confirmed"):
        fn = FETCH.get(a.platform)
        try:
            if a.platform == "telegram":
                out[a.id] = fetch_telegram(session, a)
            elif fn:
                out[a.id] = fn(session, a, transport=transport)
        except Exception as e:  # noqa: BLE001
            log.warning("social %s %s: %s", a.platform, a.handle, e)
    return out
