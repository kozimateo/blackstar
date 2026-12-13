# Rental Check validation: 10 real + 10 scam listings

- **Real:** 5 Airbnb and 5 Booking.com listings in Athens, found by web search (Dec 2026).
- **Scam:** 10 fake Airbnb/Booking listing and payment pages from the open Phishing.Database list (MIT licence),
  e.g. `airbnb.listing-893140.com`, `booking.com-31t.prop5253145.homes`, `alrbnb-rental.co.uk-view-results.me`.
- **Correct** = real not judged "likely scam"; scam judged "likely scam".

| | Result |
|---|---|
| Real Airbnb (5) | 5 × "no red flags"; the Greek ΑΜΑ registration number read from each listing (e.g. 00001381481) |
| Real Booking.com (5) | 5 × "unknown": Booking shows a robot check to automated readers, so only the address could be checked (no false alarm) |
| Scam (10) | 10 × "likely scam": each address imitates Airbnb or Booking without being their site |
| **Total** | **20/20** |

Fixed during validation: platform interface icons were being compared as listing photos (they look the same on every
listing, so real listings were wrongly marked "photos reused"); only listing photos are compared now. The registration
block inside Airbnb's page data is now read. Most scam pages were already offline; the address alone decided them.
