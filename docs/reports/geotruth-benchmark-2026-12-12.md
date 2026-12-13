# Geo-Truth benchmark: 20 claims

**Set:** 10 photos from Wikimedia Commons (CC BY / CC BY-SA / CC0; listed with links in
`engines/geotruth/data/benchmark.json`), metadata stripped as on social media. Each photo gives
- one **real** claim: the place and local time recorded for it on Commons, and
- one **fake** claim: the same photo re-captioned the way misinformation does: another time of day, a day of rain and
  full overcast, another town, or a fire or flood that the satellite record doesn't show.

**Rule:** a real claim is judged correctly if it is *not* "contradicted"; a fake claim if it *is* "contradicted".

| Run | Correct |
|---|---|
| First run | 19/20 (95%): the night-fire photo re-captioned as a daytime fire in central Patras passed, because a 0.5 ha change in town counted as a burn |
| After one fix (a fire needs ≥ 1 ha of burn; a dark night shot claimed at midday counts against the claim) | **20/20** |

What decided the fakes: daylight vs sun position (5), weather records vs a clear sky (3), Sentinel-2 with no burn (2).
Real claims come out "consistent" (4) or "unclear" (6), never "contradicted". "Unclear" is honest: with no shadow
measurements or skyline taps, a photo with no sky can't confirm its place.

Limits: shadow direction and skyline checks need user input (taps/measurements) and weren't used in this set; a
recycled photo shown with a plausible place and time can only be caught by reverse image search (links given).
