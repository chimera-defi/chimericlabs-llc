# BREACH counters

Run `sudo /usr/local/bin/breach-stats` on the host to see today, the last seven UTC dates and all time. Add `--days 30` for a single window or `--json` to read the numbers in a script. The game offers no way to read, edit or reset those totals.

## Reading the report

The first five columns count visits. A visible top-level page load counts once. Refreshing starts another visit. A visit can reach each of these milestones once, even across several attempts.

- **Started** means the player reached a live manual run. Watching a replay, trying on an outfit or failing to start WebGL earns no start.
- **Finished** means the game showed the manual results screen at 30 seconds.
- **Landed** means the game awarded its whale stamp. This happens during the run. Quitting afterward keeps the landing.
- **Both** requires landing and finishing on the same attempt. A landing followed by a restart and a missed finish does not qualify.

The last three columns include repeats. Divide Started by Visits for the start rate. For a completion or landing rate among starters, divide Finished or Landed by Started. Each event uses its UTC date, so a run across midnight can span two days. Use all time to avoid that boundary. These are best-effort counts. A blocked request can leave a gap, and a forged request can inflate a total.

## Where the visits came from

Use [this link for X](https://chimericlabs.xyz/demos/breach/?src=x). FilmKit and its GPTina watch page link to [the FilmKit route](https://chimericlabs.xyz/demos/breach/?src=filmkit). The game still recognises X, Twitter and t.co referrers on the original untagged link. A copied tag can travel with a link. Other means a different known referrer. Unknown covers direct opens and missing or invalid referrers.

Source classification happens in the browser. The counter sends a fixed source and event, without cookies or a referrer header. It stores only a UTC day, source, metric and count. No per-visitor or per-run record is written. There is no historical backfill. The player's local score and wardrobe stay in the game.

## Checking a release

- Open [the uncounted game](https://chimericlabs.xyz/demos/breach/?stats=off) for manual QA. The hosted script also skips WebDriver, embedded copies, Global Privacy Control and Do Not Track.
- From the repository root, run `node --test scripts/breach/*.test.mjs` on Node 24. The tests use a temporary database and local socket. They also check that the packaged player still exposes the expected scoreboard.
- If the player changes, recheck the watch flag, finish heading and whale stamp in a browser. The offline game has no counter code. The wrapper reacts to scoreboard changes without reading controls.
- The collector runs from `/usr/local/lib/breach-counts/collector.mjs` via the socket and service in this directory. The existing share proxy includes the exact path from `route.caddy`. Only that path reaches this service. Keep the database out of the web root. The systemd state directory survives upgrades.
- To check the HTTPS route without writing data, POST the literal text `check` as `text/plain` with the site origin. Expect 204, the site's CORS origin and an empty response. A GET should return 405.
- Keep access and debug logging off for this path, including at any upstream proxy. Install the route before the page so failed requests also get the private error response. If the site already has a `handle_errors` block, put the counter's error handler there before its fallback. Caddy selects error handling at site scope.
- To retire the feature, remove the wrapper import and tagged links first. Retire only the dedicated route and socket after cached clients have aged out. Preserve the stored totals.
