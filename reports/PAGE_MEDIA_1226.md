# PAGE_MEDIA_1226 — film page data vs the files

Scope: all 27 research/filmkit/films.json entries; every video on research/abc/index.html (18), research/shadows/index.html and all 98 watch/*/index.html pages; local links on those 100 pages.

## Findings

| finding | file:line | fix |
|---|---|---|
| lantern-thief poster matches no frame of its film (best frame corr 0.59 at t=19.33 s, MSE 2697 where exact frames score <60; artwork re-styled, only the caption text survives) | research/filmkit/films.json:85 poster `lantern-thief-poster.jpg`; referenced research/filmkit/index.html:115, watch/research-filmkit/lantern-thief/index.html:58 | poster swap superseded by PR #658 (story frame at 25 s, girl fox and lantern); this audit proposed the t=2.0 s card frame, not landed here |

## Checked clean

- films.json numbers vs ffprobe: width/height exact for all 27; duration within display rounding everywhere (largest container-duration gap 0.044 s neon-1 57.344 vs 57.3).
- Posters of the other 26 films match a frame of their film (grayscale corr ≥0.97 at fps=6 sampling; exact frames where MSE <60: shrek-mug 12.1 @9.17 s, whale 12.7 @9.17 s, twelve-countries 4.1, neon series 6-8).
- 100 pages: every video has a poster attribute and an existing non-empty poster file (0 missing); 119 unique video srcs all decode clean (`ffprobe -v error`, returncode 0); every `<track>` captions file exists non-empty (shadows.vtt 27 cues); 1242 local href/src refs, 0 broken (root-absolute `/assets/...` resolved against repo root, all exist).
- films.json not edited, so `scripts/build_filmkit_page.py` not re-run; the poster swap itself landed as PR #658, not here.
- `uvx --with pillow python3 scripts/share.py check .` -> share tags ok on 132 pages (re-run on this branch).
