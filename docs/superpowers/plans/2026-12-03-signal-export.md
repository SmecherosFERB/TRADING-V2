# Signal Export (.md) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A "Download .md" button on the Signal detail page that downloads a self-contained Markdown file with everything Claude needs to judge the signal.

**Architecture:** A pure renderer `app/export.py` builds the Markdown from the stored signal dict, its bars, the regime of the signal date and current settings; a FastAPI route serves it as an attachment; the frontend adds a download link.

**Tech Stack:** existing (Python, pandas, FastAPI; React/TS).

**Spec:** `docs/superpowers/specs/2026-12-03-signal-export-design.md`

## Global Constraints
- One button only: "Download .md". File name `TRADING-V2_<SYMBOL>_<setup>_<YYYY-MM-DD>.md` (symbol with `/` replaced by `-`).
- Sections in the spec's order, with exactly these H2 headings: `## Request`, `## Signal`, `## Trade plan`, `## Historical odds`, `## Tracked outcome`, `## Market regime`, `## News & sentiment`, `## Price data`, `## How this app works`.
- Bars and indicators use only data up to and including the signal date (no look-ahead in the export).
- Last 120 bars in the table. Settings values come from `get_param` at export time.
- Nothing is sent to external services.

## Review Focus
1. **Signal with no stored bars** (cache wiped) → file still renders; Price data says "Price history not available". → test in Task 1.
2. **Old signal without context / without regime row / without outcome** → each section says what is missing instead of crashing. → test in Task 1.
3. **Crypto symbol or symbol with a dot (BRK.B)** → valid file name and no earnings line. → test in Task 1.
4. **Signal date older than the last cached bar** → bars truncated at the signal date. → test in Task 1.
5. **Very small prices (crypto at 0.00001)** → prices shown with enough significant digits (not 0.00). → test in Task 1.

---

### Task 1: Markdown renderer + endpoint

**Files:** Create `backend/app/export.py`; Modify `backend/app/api.py`; Test `backend/tests/test_export.py`.

**Interfaces — Produces:**
- `export_filename(signal: dict) -> str`.
- `render_signal_markdown(signal: dict, bars: pd.DataFrame | None, regime: dict | None, now: datetime, version: str) -> str` — `signal` is the dict returned by `db.get_signal`; `regime` is the stored regime JSON for `(market, as_of <= signal_date)` latest (new `db.regime_on(conn, market, day) -> dict | None`). Price helper `fmt_px(x: float) -> str`: ≥ 1000 → 2 dp with thousands separators; ≥ 1 → 2 dp; < 1 → 6 significant digits.
- Key levels computed on bars truncated to `<= signal_date`: last close, SMA 20/50/150/200, EMA 20, ATR14 (+ % of close), 52-week high/low (252 bars stocks / 365 crypto) and % distance, 20-day avg volume and avg dollar volume, returns over 21/63/126/252 bars (shown as 1M/3M/6M/12M); "n/a" where history is too short.
- "How this app works" lists: data sources; end-of-day timing; one-line rule per setup (from a dict `SETUP_RULES` in export.py); score components with current weights and Confirmed/Watch thresholds; R and expectancy definitions; simulation rules (costs per market, same-bar → stop, max holding bars, buy-stop expiry bars, target R); veto rules (earnings window, veto tags per market, crowded/bearish thresholds).
- `GET /api/signals/{id}/export.md` → 200 `text/markdown; charset=utf-8` with `Content-Disposition: attachment; filename="<export_filename>"`; 404 `"Signal not found"`.

- [ ] **Step 1: Failing tests** — `test_sections_in_order` (seeded signal with context, regime, outcome, 300 bars → the nine H2 headings appear in order; contains symbol, plan stop price, a headline title, "Monte Carlo"); `test_bars_truncated_at_signal_date_and_120_rows` (Review Focus 4: bars extend 10 days past the signal date → no table row dated after it; exactly 120 data rows); `test_missing_bars_context_regime_outcome` (Review Focus 1–2: bars None, context None, regime None, outcome None → renders; contains "Price history not available", "No news/sentiment recorded", "Regime not available", "Not tracked"); `test_filename_and_crypto` (Review Focus 3: BRK.B → `TRADING-V2_BRK.B_vcp_2026-12-01.md`; crypto signal has no "Earnings" line); `test_small_prices` (Review Focus 5: `fmt_px(0.0000123456) == "0.0000123456"`, `fmt_px(60430.41) == "60,430.41"`); `test_export_endpoint` (API: 200, content-type markdown, attachment filename; unknown id → 404).
- [ ] **Step 2:** `uv run pytest -q tests/test_export.py` → FAIL. **Step 3:** Implement. **Step 4:** Full suite + ruff PASS.
- [ ] **Step 5:** Commit `feat: markdown export of a signal for Claude`.

---

### Task 2: Download button + check

**Files:** Modify `frontend/src/lib/api.ts` (`signalExportUrl(id): string`), `frontend/src/pages/SignalDetail.tsx`; Test `frontend/src/pages/SignalDetail.test.tsx`; Modify `README.md` (one paragraph under "Reading a signal").

- Header gets a right-aligned `<a href={signalExportUrl(s.id)} download>` styled as a ghost button with a download icon and text **Download .md**, `title="Download everything about this signal as Markdown, to attach in a Claude chat"`.

- [ ] **Step 1: Failing test** — SignalDetail (mocked `getSignal`/`getBars`) renders a link named "Download .md" with `download` attribute and href `/api/signals/7/export.md`.
- [ ] **Step 2:** `npm test` → FAIL. **Step 3:** Implement. **Step 4:** `npm test`, `npm run build` PASS.
- [ ] **Step 5:** Demo server: download the file for one signal with `curl`, read it end to end for correctness and completeness; Playwright screenshot of the header at 1440 and 390 widths.
- [ ] **Step 6:** Commit `feat(frontend): download signal as markdown`; push.
