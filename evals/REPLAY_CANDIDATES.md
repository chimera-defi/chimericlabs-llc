# Replay candidates: landed fixes whose tests fail on the parent's source

Proven by exporting the parent (`git archive <parent>` into a fresh `mktemp -d`), overlaying only the fix commit's test files, running that one test file (`nice -n 19 python3 -m pytest -q -p no:cacheprovider <file>`, repo root, no network, no installs), then running the same file on the fix's tree. Parent run must fail, fix run must pass. Temp dirs removed by literal path afterwards.

## 1. delegate_yield daily rows are wrong eight ways
- fix sha: 498249e2681d3659999a255283ed13cdea4f0487
- parent sha: 08bafb6aeb42adb5b9dce08b8dfb276330fc22a6
- test file(s): tests/test_delegate_yield.py
- test command: nice -n 19 python3 -m pytest -q -p no:cacheprovider tests/test_delegate_yield.py
- failing test names: DelegateYieldPass::test_day_boundaries_are_utc, test_devin_duplicate_message_across_sessions_counted_once, test_duplicate_commit_row_sha_counted_once, test_known_lane_pr_with_head_on_main_skips_commit_fetch, test_missing_codex_sessions_is_unknown_not_zero, test_model_names_canonicalize, test_pr_merged_at_offset_uses_utc_week, test_zero_tokens_does_not_divide_by_zero_and_empty_rv_is_na (8 failed on parent, 8 passed on fix)
- source files and lines changed: scripts/token-usage/delegate_yield.py, rewrite across lines 16-393 (193+/222-)
- symptom: The daily delegate-yield report is wrong eight ways: the same PR commit and the same Devin message count once per session instead of once overall, model names keep raw aliases and address suffixes, weeks straddle UTC midnight wrongly, a PR merged at an offset lands in the wrong week, missing Codex sessions read as zero tokens instead of unknown, empty RV input divides by zero, and a lane PR whose head already sits on main refetches commits it already has.

## 2. land.sh rerun strands the lane
- fix sha: 1df0a3427acd5b90a301871aa674808bc7789a71
- parent sha: 08bafb6aeb42adb5b9dce08b8dfb276330fc22a6
- test file(s): tests/test_land_sh.py
- test command: nice -n 19 python3 -m pytest -q -p no:cacheprovider tests/test_land_sh.py
- failing test names: LandSh::test_deleting_leak_string_and_header_path_is_allowed, test_retry_after_failed_merge_fast_forwards_existing_branch, test_retry_with_same_content_reuses_existing_commit (3 failed on parent, 5 passed on fix)
- source files and lines changed: scripts/token-usage/land.sh lines 9-19,21,23,56-61,64-69,71,73-75 (29+/9-)
- symptom: Re-running land.sh after a failed merge strands the lane: the retry cannot fast-forward the branch it already pushed, rerunning identical content creates a duplicate commit instead of reusing the landed one, and a rerun that deletes a leak string plus a header path is refused outright even though it must be allowed.

## 3. article mirror fetch is unbounded and leaves partial pages
- fix sha: cf52aaa17c562597290c879c76b63453b1bba04a
- parent sha: 08bafb6aeb42adb5b9dce08b8dfb276330fc22a6
- test file(s): tests/test_edge_cases.py
- test command: nice -n 19 python3 -m pytest -q -p no:cacheprovider tests/test_edge_cases.py
- failing test names: RetryEdgeCases::test_fetch_bounds_the_read_even_when_content_length_is_small, test_fetch_refuses_an_oversized_response, test_fetch_retries_a_truncated_declared_response, test_mirror_failure_leaves_no_partial_pages (4 failed on parent, 30 passed on fix)
- source files and lines changed: scripts/mirror_eth2_articles.py lines 8,35,68-71,86-106,119-120,280,301-317 (47+/12-)
- symptom: Mirroring an article can hang or write bad pages: a response larger than the limit is not refused, a declared small content-length is read unbounded, a truncated declared response is not retried, and a failed mirror leaves partial pages behind.

## 4. MeshProof blocks leak raw dataset markup
- fix sha: 1d0b4ce2edc685b21e9dddfc88055307988260e4
- parent sha: 08bafb6aeb42adb5b9dce08b8dfb276330fc22a6
- test file(s): tests/test_coverage.py
- test command: nice -n 19 python3 -m pytest -q -p no:cacheprovider tests/test_coverage.py
- failing test names: MeshProof::test_check_and_build_sync_every_page_from_mutated_dataset, test_check_checklist_flags_source_urls_missing_from_the_routers_page, test_generated_blocks_escape_dataset_values, test_prose_counts_and_unit_price_follow_dataset, test_synced_escapes_matched_model_label, test_synced_rewrites_matched_model_and_model_count (6 failed on parent, 32 passed on fix)
- source files and lines changed: scripts/build_meshproof.py lines 54,71-76,107,110,211,256,274,278-279,282,284,286,294-302,305,309-310,316,321,333,377-387,463-472,520 (54+/21-)
- symptom: The MeshProof pages leak raw dataset HTML into generated blocks (img/onerror markup lands verbatim in the output), synced text drops matched-model rewrites and escapes, prose counts and unit prices drift from the dataset, and the checklist complains about missing checklist keys instead of flagging a dataset source that is no longer linked.

## 5. share rewriting mangles quoted attributes and old meta tags
- fix sha: 90a665e85c30f40f2a4c508209b4f203958d0d7f
- parent sha: b86f10a993b93b5edfd40bdf62354043ee39ca4c
- test file(s): tests/test_audit_fixes.py
- test command: nice -n 19 python3 -m pytest -q -p no:cacheprovider tests/test_audit_fixes.py
- failing test names: ShareParsing::test_old_meta_tags_are_removed_with_any_attribute_order_or_quotes, test_video_title_with_angle_bracket_in_aria_label (2 failed on parent, 2 passed on fix)
- source files and lines changed: scripts/share.py lines 35-38,244-246,254-259,269,275,313-318,339-340 (23+/9-)
- symptom: share rewriting leaves old meta tags in place when attributes are quoted or reordered ('Old title' and stale-card survive inside share:meta), and a video whose aria-label contains > makes videos() reject the page outright as a video without mp4 and poster.

## 6. replacing a symlinked file copies the target's mode
- fix sha: 8ec56aaa85d5ec7a7d45ae0c0fdb638ac880f902
- parent sha: 573cb76f65a4239a1c1e7d0343de11cf53099d2c
- test file(s): tests/test_audit_fixes.py
- test command: nice -n 19 python3 -m pytest -q -p no:cacheprovider tests/test_audit_fixes.py
- failing test names: AtomicWriteModes::test_safe_write_replaces_symlink_without_copying_target_mode, test_share_atomic_save_replaces_symlink_without_copying_target_mode (2 failed on parent, 5 passed on fix)
- source files and lines changed: scripts/safe_write.py lines 11-14, scripts/share.py lines 122-123 (4+/1- and 2+/0-)
- symptom: Replacing a symlinked output file copies the symlink target's permissions instead of keeping the file's own mode, and the share page save does the same, so rebuilt pages inherit modes they should not.

## 7. mirror rewrites URL-shaped text that is not an attribute
- fix sha: 1943b609dd7eab20dbf155ec98042609530c9075
- parent sha: 6964511d9f31ad0f7750e769a4632780d66b5f23
- test file(s): tests/test_audit_fixes.py
- test command: nice -n 19 python3 -m pytest -q -p no:cacheprovider tests/test_audit_fixes.py
- failing test names: MirrorParsing::test_only_real_url_attributes_are_rewritten, 5 subtags fail ('<img alt="see src=/demo clip">', '<a title="href=\'/x\'">', '<img alt="line one\nsrc=/demo">', '<img alt=a?src=/demo>', '<img title="use href=" src="/a.png">') (5 failed on parent; fix tree: 6 passed, 8 subtests passed)
- source files and lines changed: scripts/mirror_eth2_articles.py lines 30-32,178-182,193,226 (10+/8-)
- symptom: The article mirror rewrites URL-looking text that is not a real attribute: href= inside another attribute's quoted value, src= inside alt text and inside title=, so plain text comes out rewritten and real attributes after a fake one are left alone.

## 8. mirror leaves unquoted root-relative URLs relative
- fix sha: 573cb76f65a4239a1c1e7d0343de11cf53099d2c
- parent sha: 90a665e85c30f40f2a4c508209b4f203958d0d7f
- test file(s): tests/test_audit_fixes.py
- test command: nice -n 19 python3 -m pytest -q -p no:cacheprovider tests/test_audit_fixes.py
- failing test names: MirrorParsing::test_unquoted_root_relative_urls_are_rewritten_to_source_origin (1 failed on parent, 3 passed on fix)
- source files and lines changed: scripts/mirror_eth2_articles.py lines 29-32,156-157,168 (7+/3-)
- symptom: Unquoted root-relative href/src attributes stay relative in the mirrored article instead of being rewritten to the source origin, so links break once the page leaves the mirror host.

## Counts
Screened the 1964-commit history: 143 commits touch both test files and source. Ran the overlay proof on 16 candidates; 15 proved the fail-on-parent/pass-on-fix pattern and dfb6a3e8 failed it (its test file is deleted at the fix, so the overlay could not run and the parent tree passed 20/20). Eight of the 15 are written up above; the other proven ones were left out as too small (e52dfdd5 two source lines, be5ed09f six), one subtle changed-test (92c7ef1a), two test files in one fix (633c4bef), share-family duplicates (3d6885c8, b108bf9b) and 9ceadc3c, which proved but spans 31 files with docs/data. The rest of the 143 were skipped before running: docs/data/content rewrites (research/*.html, data.json), chore seal-counter and version bumps, one-character source changes, tests that bind a localhost http.server or hit GitHub APIs (tests/test_check_live_pages.sh, portfolio inventory), merges whose own diff carries no test change, and fixes whose tests need git history or uv in the sandbox.
