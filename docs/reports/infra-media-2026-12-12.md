# Infra X-ray on Greek and Cypriot news websites — first run (12 Dec 2026)

**What was run:** `media-sync` (Wikidata) listed 290 outlets in Greece and Cyprus, 152 of them with a website.
`infra-crawl --media` took one dated snapshot of each site (DNS over HTTPS, certificate transparency, RDAP, the
home page's analytics and ad account ids). 144 snapshots, 0 failures, 116 sites answered 200, 4 min 46 s with 10
parallel workers.

**Ids found on home pages:** GA4 57 sites, AdSense 47, Tag Manager 33, old Google Analytics 18, Meta pixel 15,
Google Ads 8, Yandex 6, Hotjar 2, TikTok 2.

**Shared-account networks (weight ≥ 0.9; shared hosting, parking nameservers and platform front-end IPs excluded):**

| Sites | Shared ids | Declared owner (Wikidata) |
|---|---|---|
| antennapacific.gr, antennasatellite.gr | Google Ads account, server, nameserver | both Antenna Group — **matches** |
| ot.gr, tanea.gr | AdSense account | both Alter Ego Media — **matches** |
| skairadio.gr, skaitv.gr | Google Analytics property | both SKAI Group — **matches** |
| mad.gr, madtv.com.cy, argolika.gr, elthraki.gr, greca994.gr, thrakinet.tv | one AdSense account on all six; mad.gr + madtv.com.cy also share GA4, Tag Manager, Yandex | only mad.gr has a recorded owner — **lead** |
| arttv.info, stoxos.gr | AdSense account | owner recorded for arttv.info only — **lead** |
| keedoo.gr, nickelodeon.gr | AdSense account, GA property | none recorded — **lead** |
| lampsifm.gr, rockfm.gr | AdSense, Meta pixel, Tag Manager | none recorded — **lead** |

**Reading it:** every network whose sites have a recorded owner on both sides joins sites of the same group, which
is the check that the method finds real links. The other four are leads for a reviewer, not findings: an ad-sales
partner can run several publishers under one AdSense account ("Multiple Customer Management"), and a web agency can
leave its own tags on client sites. The next step for each is the ownership register and the sites' own imprint
pages. A first fix came out of this run: a parking nameserver (dns-parking.com) and Google's shared front-end
addresses first linked unrelated sites; both are now excluded.
