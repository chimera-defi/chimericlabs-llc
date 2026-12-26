# Trading-bot page: data and build

- `data.json`: every figure in the sweep sections. Written by `scripts/data/trading_bot_export.py` from the read-only on-chain scripts (`the private research repo/onchain/`). `meta` holds generated_at, rows, first, last, source and method, the same shape as `research/data/meta.json`.
- `page.src.html`: the page. `{{path|fmt}}` pulls a value from data.json. `<!--need: expr-->` pins a claim in the words to the data.
- `build.py`: renders `index.html`. Fails on a missing value or a broken pin. Prints how many numbers are still typed in the source.
- Refresh: `scripts/data/refresh_trading_bot.sh ONCHAIN_DIR` (the private research repo's `onchain/` folder). Never edit `index.html` by hand.

## Shared data layer
The export also writes research/data/trading_bot_daily.csv and a `trading_bot` section in research/data/meta.json (generated_at, method, rows, source), the same shape as the `commits` section.

Method note: windows 15, 16, 17 and 19 Nov took their own-transaction list from public RPC receipts instead of Blockscout (`OWN_SOURCE=rpc`). That path misses own transactions that reverted without a Transfer log. In the 19 Blockscout windows those cost $1.92 of gas in total, so the net figures do not move.
