# Page-inventory paired-probe eval, 26 Dec 2026

Probe: `scripts/check_page_inventory.py BASE HEAD`. For each changed `research/**/index.html`
it compares h2/h3 titles and table/svg/figure counts. A heading, or a whole block whose
count drops to zero, is a finding unless the head page links to the heading by name, a head
heading keeps most of its words (>=60%), or the commit message has a `removes: <what>` line.

## Known removals (recall)

| probe | before (h2/h3, svg) | after | verdict |
|---|---|---|---|
| 779745af token front page | 24 h, 21 svg | 7 h, 0 svg | reported: donut h3 + `article-donut`; weekly "work and outcomes by provider and week" h3 |
| weekly tokens chart (dropped by 779745af, restored 2f63d625) | weekly outcome chart present | absent | reported (same commit as the donut) |
| b119226 ethereum-keys diagrams | 44 h, 9 svg | 15 h, 5 svg | reported (headings + diagrams) |
| b46b12c wren section | 14 h | 8 h | reported (7 headings) |
| 4f8fdd2 lane-bench data | 5 h | 0 h | reported (work/review briefs, findings, method, links) |
| 091a4a4 abc/claim section | 13 h | 12 h | reported ("how to read this page") |

## Last 100 first-parent merges touching research/**/index.html (false alarms)

13 merges flagged; each diff read and labelled. 12 real (headings/sections genuinely gone:
#617, #602, #599, #598, #597, #596, #595, #594, #593, #592, #607, #546). 1 false: #589
`swarm-speed-repl`, where "Code Mode, goose and Spotlight" was split into two headings
"Spotlight: where it helped" + "Code Mode with REPL: the exact setup" (content kept).

Number-only bumps (#692, #631, #618) and pure rewordings (#614, #612, #590, #587, #526)
are already waived by the digit/word normalisation.

## Verdict

recall 6/6, false 1/100, wired yes: step "Changed research pages keep their headings and
charts" in .github/workflows/tests.yml plus tests/test_page_inventory.py. Check
`python3 scripts/check_page_inventory.py 779745af^ 779745af` reports the donut. sha: 4d28ffad492a7f8d977577db61c9b71ff5b6d645.
