# Cleanup of deferred review items (3) and sturdier daily runs (4) — design

Date: 2026-12-04 · Status: approved in conversation ("START 3 … 4"); the how was handed to Claude.

## 3. Deferred review items (each fixed with a test that fails first, or ruled)

**Positions / Signal / Stats UI**
- A1 Default dates (I bought / I sold) use the local date, not UTC.
- A2 Positions: error state instead of an endless skeleton; failed dismiss and invalid stop input show an error.
- A3 Stats: PerformanceCard and TrustSection show an error when the request fails (not "not enough data" / skeleton).
- A4 Signal page: a sold position shows "Position closed … sold at …" with formatted numbers.
- A5 `PATCH /positions/{id}` on a closed position → 409.
- A6 Closing a position refreshes the open signal page.
- A7 Accessibility: dismiss buttons name the symbol; risk bar is a meter; regime card header is a valid button;
  Admin tab focus rings not clipped.
- A8 Toasts sit above the phone tab bar.
- A9 Short marker violet (Stats table, Today chip).
- A10 Calibration live series labelled "Live (all setups)".
- A11 Data quality counts use the same unit (symbols) for warnings and skips.
- A12 `GET /api/positions` does not read bar files for closed positions.

**Engine / backend**
- B1 Earnings alert names the date ("earnings on Tue 8 Dec"), so it is never stale.
- B2 Alert prices use the app's price formatting (cheap coins no longer "0.00").
- B3 A BUY that rounds to 0 shares becomes WAIT ("size rounds to 0 at your capital") and uses no slot.
- B4 Limit message separates open risk from risk reserved for higher-ranked BUYs.
- B5 An older signal opened on its own page is allocated after today's BUYs (respects their reserved budget).
- B6 A share-offering filing no longer vetoes a short.
- B7 Ruling: tracked open signals keep being re-simulated with current trail/cost settings (as max_bars, target and
  costs always were); documented in the README. Storing a parameter snapshot per signal is out of scope.
- B8 Stats fingerprint hashes only what changes simulated trades (+ validation.recent_years); meta rows are not
  returned by `/api/settings`.
- B9 Trailing alerts match the simulator: partial_trail rest-exit can fire on the half-fill bar; the chandelier uses
  the opening day and the original stop, so editing the stop does not create a duplicate alert.
- B10 Performance: a stored 0% risk is kept (not replaced); crypto annualises with 365 calendar days.
- B11 Report generation is serialised (matplotlib is not thread-safe).
- B12 Export: insider rows labelled when not an open-market trade; exit-rule text uses the signal's market.
- B13 Data quality: older duplicate/out-of-order dates are warnings; failure labels come from the check name; a
  missing column or bad type is an error.
- B14 Sector lookup "not found" does not trip the source breaker.
- B15 `pick_odds` / `apply_gate` require the market (demo script fixed).
- B16 One-time migration: Admin overrides of the exit rule / score weights saved before per-market settings are copied
  to the crypto keys, so the user's choice keeps applying to both markets.
- B17 Score lab: groups labelled as groups with their share; public config helper instead of private names.
  Ruling: the lab's universe-prior window and price cleaning stay (differences are immaterial; documented).
- B18 Frequent filers still get the S-3/S-1 shelf warning (only 424B2/424B3 are ignored for them).

**News**
- C1 Google window follows `hours` (when:1d/2d/3d/7d); Reddit time span follows `hours` (day/week).
- C2 Tickers shorter than 4 letters: Reddit searches finance subreddits without the bare ticker; HN skips the bare
  ticker when no company name is known.
- C3 Company-name matching is case-sensitive ("price target" no longer matches Target).
- C4 Finviz: table present but no rows → "unavailable"; dates parsed before success is recorded.
- C5 Source counts show items found before duplicate merging; items with an empty title are keyed by link.
- C6 Only http/https links; relative links resolved.
- C7 News page: invalid `hours`/`market` in the URL fall back; inputs follow Back/Forward; platform filter resets when
  the window changes; the cached label shows the age.

## 4. Sturdier daily runs
Problem: Yahoo rate-limits (429) from some networks; with ~1,800 stocks a run slows down (retries with sleeps) and
symbols are skipped silently (only a list of names in the run summary).

1. **Skip up-to-date symbols**: if the cached bars already include the session, no request is made (re-runs and
   hourly catch-ups become near-instant).
2. **Source breaker**: after 5 consecutive rate-limit/server/network failures, a source is skipped for 2 minutes and
   the chain goes straight to the backup (Stooq for stocks, the Binance mirror/Yahoo for crypto); then it is tried
   again. Symbol-specific failures (404, empty data) do not count.
3. **Smarter retries**: honour `Retry-After` (capped at 10 s) with jitter; no retry sleep on a source whose breaker is
   open.
4. **Retry pass**: symbols that failed in the parallel pass are retried once, after a short pause, with fewer workers.
5. **Cached fallback**: if every source still fails but the cache already has the session's bar it is used;
   otherwise the symbol is skipped.
6. **Run summary**: per-source counts (`yahoo`, `stooq`, `cache`, `up to date`), the retry count, duration, and a list
   of skipped symbols with a reason (`all sources failed: …`, `no data`). Admin → Runs shows it.

Non-goals: paid sources, new providers, intraday data.
