# ABC page claims audit, 25 Dec 2026

State of record: proofs posted 14 Dec, 41 passed a computer (Lean) check, statement match open, no peer review found.
Line numbers are origin/main before this commit.

## Applied
| file:line | stale or contradicts | replacement |
|---|---|---|
| research/abc/index.html:352 | note cites a "checked: not yet" stamp the re-rendered abc-p2-open no longer has | "What abc would open, if the proofs hold." |
| research/abc/index.html:475 | says third worry only is open; abc-p6 also names peer review | "The proofs were posted and passed a computer check. Still open: do the statements match the famous ones, and peer review." |
| research/abc/index.html:162 | lesson pictures: a few are now re-cut | "Most of their pictures were made before the proofs came out." |
| research/abc/pillars/index.html:112 s01 | "geometric twin" vs film "geometry side", "not a twin" | "The geometry side of the abc conjecture" |
| research/abc/pillars/index.html:112 s07 | "Take the 6th root: abc in disguise" (dropped step) | "A close cousin of abc", new alt, still re-cut |
| research/abc/pillars/index.html:168 v01 | nested layers put abc inside Faltings; film fans out | "One inequality by Vojta reaches abc, curves and surfaces", new alt, still re-cut |
| research/abc/pillars/index.html:168 v07 | "Four layers, from abc to Vojta" nesting, not in film | item and v07.jpg removed; "Eleven pictures" -> "Ten pictures" |
| research/abc/pillars/index.html:189 l10 | undated still and alt say "claimed (sorry)" | alt "... above ERH, Artin and Dedekind marked checked, match open.", still re-cut |
| research/abc/primes/index.html:304 e15 | undated still and alt say "CLAIMED, not checked" | alt "... with its three parts named, tagged CLAIMED, computer-checked.", still re-cut |

## Left as is (dated, so accurate)
- claim/index.html:81 s04, :150 s24 ("7 December" captions).
- pillars s10, r10, v11 (captions "7 December ..."); these are older cuts than the current chapter films.
- primes "claim as it stood on 8 December" block (e21, f09, w13).
- pillars l08 alt "contingent on verifying the proof": still true while statement match is open.
- claim/index.html: no stale sentence found.

## Not covered
- Films checked from 12 frames each, not every frame. watch/ pages only had their meta descriptions read.
- "updated 24 Dec" page dates not bumped.
- No 390/1280 screenshot proof made (pr-form asks for it before a PR).

## Checks
- uvx --with pillow python scripts/share.py check . -> share tags ok on 132 pages
- python3 scripts/seo.py check -> SEO check passed (23 articles).
