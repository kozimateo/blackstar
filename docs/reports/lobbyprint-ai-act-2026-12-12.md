# M1 Lobby Fingerprint — first real run (EU AI Act)

**Data:** 771 amendments from the Parliament's report A9-0188/2023 (procedure 2021/0106(COD), 22 May 2023), amended
column only; 404 organisation submissions to the Commission's "Have your say" on the AI Act (publications 14488 and
13340, 2021, with attachments). 33 feedbacks from individual citizens were skipped and not stored.

**Method:** 8-word fingerprints (1 in 4 kept) in an inverted index over the submissions, then exact word alignment around
the densest shared region. The Commission's own proposal text (the left column of the report) is masked as boilerplate,
as is standard legal phrasing and any 8-word phrase used by many organisations. A match needs ≥ 25 words in a row, or
≥ 60% of the amendment's own words (and at least 20 of them), from a submission dated before the amendment.

| Step | Matches |
|---|---|
| Without masking the proposal text | 191 (almost all are submissions quoting the Commission's text) |
| With the proposal masked | 3 |
| With the 20-word floor on share-based matches | **1** |

**The one match (L01, strength 0.85):** Amendment 75 (new recital 41a: the list of EU and international law that already
applies to AI) matches 74 words in a row (87% of the amendment) of the submission by ALLAI, filed 654 days earlier.
Possible innocent reason, shown on the flag: both may come from the same earlier text (the High-Level Expert Group's
guidelines). This is the kind of case a reviewer checks; it is not a finding.

Dropped by the floor: a one-line ISO risk definition (Siemens Healthineers) and a standard citation of the EDPB/EDPS joint
opinion (University of Birmingham LEADS Lab).

**Limits:** the EP Open Data API does not publish committee or plenary amendment lists, only reports, draft reports and
opinions, so tabled-by authors are the rapporteurs; L02 (tabler met the lobby) needs MEP meeting data, which the EP
publishes per MEP (next step). Done-when for M1 (reproduce known copied-law cases, < 10% boilerplate false hits on a
hand-checked sample) still needs a hand-checked sample.
