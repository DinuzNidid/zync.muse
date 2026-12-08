# NFSW Polygon Limit Order — lottery build, patched v2.7
NFS :: NEED FOR SWEEP :: GhostBird audit pass, 2026-12-07 · 🦞 claude.ai research · 🔬 zync · 🐉 dra69on · 👾 aoxy · 🦋 agnarez · ❤️‍🔥 0xindy · 🐇 0xfinu

## v2.7 — unknown supply is looked up, not guessed (2026-12-07)
- Problem: 33 tokens on your snapshot had no supply on file (blue chips plus BONK, USDT, WSOL, ...) and silently fell back to 1 wPOL = 1 token. A bridged token above 10B (BONK is the likely case) would have missed the 10% rule.
- Fix: the bid maker now reads `totalSupply()` on-chain at run time for any token with no supply in the files, then applies the tiers. A supply of 0 counts as unreadable.
- If the on-chain read fails too, the token is treated as unit, flagged `supply_source: unknown` and counted in the RISK line (`UNKNOWN n`). `--unknown-supply skip` drops it; `--supply SYM=N` sets it by hand. POLYDOGE keeps its built-in 855T fallback.
- Per-order fields added: `supply_whole`, `supply_source` (file | onchain | unknown).
- Tests: 98 script tests + 26 contract tests pass (in-process EVM; the on-chain read itself is only tested against mocks, not live Polygon).

## v2.6 — 10B..1T tier uses the 10% rule too (2026-12-07, your call)
- Final tiers: supply <= 10B = 1 wPOL per token; supply > 10B (the 10B..1T tier and the 1T+ set) = 1 wPOL buys 10% of total supply. ALL bids capped at 0.5x market (below, never above).
- `--gap-policy supply-pct` is the new default for 10B..1T (SPEPE EXO GONE CPR CONE NSFW VERSE GENI TEL PIKA on your snapshot); `unit` or `skip` still available. `--trillion-pct` sets the percentage for both tiers.
- Tests: 95 script tests + 26 contract tests pass (in-process EVM, no live-network run).

## v2.5 — unit tier is supply <= 10B (2026-12-07)
- Supply <= 10B whole tokens: 1 wPOL = 1 token, bid price still capped at 0.5x market (below, never above). `--unit-max-supply` changes the boundary (1e9 restores the old one).
- On your snapshot: 105 tokens in the unit tier, 71 of them capped (token worth < 2 wPOL, so 1 wPOL would otherwise buy above-market). 30 have no known supply and are treated as unit.
- The undefined gap tier is now 10B..1T: 10 tokens (SPEPE EXO GONE CPR CONE NSFW VERSE GENI TEL PIKA), default 1 wPOL = 1 token, `--gap-policy skip` drops them. Was 21 tokens at the 1B boundary.
- Trillion tier (>= 1T): 1 wPOL buys 10% of supply (v2.4), unchanged.
- Tests: 92 script tests + 26 contract tests pass (in-process EVM, no live-network run).

## v2.4 — your rule (2026-12-07): 1 wPOL buys 10% of total supply, price 50% below market
- DEFAULT NOW: `--trillion-rule supply-pct --trillion-pct 0.1` (trillion tier, supply >= 1T) and `--max-bid-ratio 0.5` (bid price <= 0.5x market, never above).
  Tiers otherwise unchanged: < 1B supply = 1 wPOL per token; 1B..1T = `--gap-policy unit` (still your call).
- If 10% of supply per wPOL would be priced above the 0.5x cap, the bid is raised to demand MORE tokens (never fewer). On your snapshot no trillion token needs it.
- POLYDOGE has no on-chain supply in the classified file, so a fallback is built in: 855,053,366,995,362 (CoinGecko total supply, 2026-12-07). Override with `--supply POLYDOGE=N`.
- Snapshot results (full quota 1.333 wPOL): POLYDOGE ~114T tokens (1 wPOL = ~85.5T), E8 13.3T, TITAN 4.67T, COLLAR 3.52T, ELON 365B, AI 264B, CULO and WOLF 133B each.
  Bid price is 6e-7x to 2.4e-4x market for all of them (deep lottery bids: they fill only after a ~99.98%+ crash).
- The old 1T-per-wPOL rule remains available: `--trillion-rule fixed`.
- Tests: 89 script tests (7 new for v2.4) + 26 contract tests, all pass on the in-process EVM. No live-network run.

## v2.3 — your model (2026-12-07 clarification)
Your picture: every token gets the full 1.333 wPOL quota (1 wPOL = 1 token; POLYDOGE 1.333 wPOL = 1.333T), bids BELOW market never above.
- Below market: --max-bid-ratio (default 0.5). Bid price <= R x market, market = LOWER of live and snapshot price. On your snapshot the 62
  above-market bids become 0 (68 orders get raised to the cap, max bid/market 0.500). `capped` and `bid_vs_ref_x` recorded. 0 disables.
- Full quota: `--full-quota` = 1.333 wPOL per order incl. the trillion set, with `--overlap`. Orders are not escrowed, so 10 tokens x 1.333 = 13.33 wPOL
  notional against a 1.333 wallet is allowed: whichever order fills first uses the balance, later fills revert (tested on-chain). Max spend = min(balance, allowance).
  Default run still uses the 0.0001 dust size: nothing real is committed unless you pass --full-quota or --bid-wpol.
- Supply tiers: <1B = 1 wPOL per token. >=1T: --trillion-rule fixed (1T tokens per wPOL, matches your POLYDOGE example) or supply-pct (default 10%).
  1B..1T has no rule from you: --gap-policy unit (default, as before) | skip. Supply from the classifier or --supply SYM=N.
- OPEN QUESTIONS (defaults chosen, change by flag): (1) "10% of supply per wPOL" vs your POLYDOGE 1.333T example: POLYDOGE total supply is ~855T (CoinGecko),
  so literal 10% = ~85.5T per wPOL (1.333 wPOL -> ~114T), not 1T. Default is fixed 1T. (2) the 0.5 cap ratio. (3) 1B..1T tokens. (4) the "+/- $1" price clause
  is not used as a filter (WETH/WBTC are in your list).
Tests (v2.3): 82 script tests + 26 contract tests.

## What was found in samb-lottery-build.zip
1. 62 of 101 bids were ABOVE market (18 above 1000x): ~0.0062 wPOL lost if filled. 39 were below market. Not a bug if intended; now measured and printed every run.
2. "sellable" for 92 tokens came from a transfer FROM THE PAIR (the buy path). It proves nothing about selling. All 106 sellability entries read true.
3. Pool-depth and deviation guards were disabled with `if False and`; --edge-bps was ignored but still printed; dead pricing line.
4. price_usd in polygon_classified.json was wrong by ~1.6e25x (USDC/wPOL reserves swapped).
5. Universe was read from the CWD at import (silent fallback to 14 tokens under cron); total committed = sell_wei x count; stale header/version.
6. Scanner: RPC failure treated as "no pool"; progress keyed by symbol; classifier relied on a hardcoded /home/hatch Etherscan path and silently treated unknown supply as 1:1.
7. POLYDOGE and WBTC sell checks were INCONCLUSIVE (reverts: zero balance / dropped connection), not passed. Both are recorded as override / inconclusive.

## What changed (nothing removed; your lottery pricing is the default and is regression-tested)
- nfsw_polygon_bid_maker.py 2.2 (base of 2.3): --pricing lottery (default, identical math: 0 mismatches vs your 101 signed orders) | spot (v2.1 behaviour). Opt-in guards in lottery mode: --min-pool-wpol, --max-dev-bps, --cap-premium, --strict-sell. Per-order bid_vs_market_x, pool_wpol, sell_check; RISK line each run. --ttl, --trillion-* and --lottery-price are flags with your defaults. Contract default = your new deployment 0x8e87…1F34. Fallback-RPC code kept.
- nfsw_polygon_token_safety.py 2.2: --discover-holder finds a real holder from Transfer logs and runs holder->pair. A batch run never downgrades a legacy True on "unknown", but DOES downgrade on a real failure.
- nfsw_polygon_classify_tokens.py (was classify_tokens.py): correct price, on-chain totalSupply, real sell-path check, treatment "unknown" when supply unreadable.
- nfsw_polygon_scan_pools.py (was scan_polygon_pools3.py): failure-safe, address-keyed, symbol de-duplication.
- Data repaired offline: price_usd recomputed (snapshot wPOL/USD 0.0603; old value kept as price_usd_old_wrong); sell_check tiers added to classified + sellability files.

## Run order
1. python3 nfsw_polygon_bid_maker.py --dry-run        (read the SKIP and RISK lines first)
2. python3 nfsw_polygon_token_safety.py <rpc> --batch SYM... --discover-holder --update nfsw_polygon_sellability.json
3. python3 nfsw_polygon_bid_maker.py [--strict-sell] [--cap-premium 10]
Scanner input is nfsw_polygon_verified_tokens.json (not in your zip); classifier output feeds the bot universe.

## Tests (98 script tests + 26 contract tests, in-process EVM, no network)
npm i solc@0.8.26 ; pip install "eth-tester[py-evm]" web3 ; copy tests/* and nfsw_polygon_limit_order.sol into one folder ;
node nfsw_test_compile.js nfsw_polygon_limit_order.sol nfsw_test_mocks.sol ; python3 nfsw_test_contract.py ; PKG=<package dir> python3 nfsw_test_scripts.py

## Not verified / known limits
- No live-network run. holder discovery depends on the RPC allowing eth_getLogs ranges; on failure it reports unverified.
- 0x8e87…1F34 was not confirmed to run the patched bytecode: compare its eth_getCode with a fresh compile (solc 0.8.26, optimizer 200).
- "verified" means a holder->pair eth_call passed. It cannot detect sell taxes or fee-on-transfer; do a tiny real swap or a fork run.
- 92 scanned tokens are still legacy-pair-origin until you run step 2. They remain in the universe by default (your call); --strict-sell excludes them.
- Above-market lottery bids are still the default; use --cap-premium to bound them. farm_lib.load_account remains unaudited.
