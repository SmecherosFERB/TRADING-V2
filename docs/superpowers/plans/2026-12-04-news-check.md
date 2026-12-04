# News Check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task.

**Goal:** One endpoint and page that aggregate news and social posts about a symbol over 24h/48h/72h/1w.
**Architecture:** `providers/newsfeed.py` — one small adapter per source returning normalised items, a parallel
aggregator with relevance filter, dedupe and a 10-minute cache; `GET /api/news/{market}/{symbol}?hours=`; React News
page + "Check news" button.
**Spec:** `docs/superpowers/specs/2026-12-04-news-check-design.md`

## Global Constraints
- hours ∈ {24, 48, 72, 168}; cache TTL 600 s; budget 10 s; excerpt ≤ 400 chars; tests offline (recorded fixtures).
- No identity sent anywhere; Reddit credentials only to reddit.com, only if the user entered them.

## Review Focus
1. **A source times out or changes format** → listed as unavailable, others still returned. → Task 1 test.
2. **Short tickers (ON, ALL) on search sources** → unrelated items dropped. → Task 1 test.
3. **Same story on several feeds** → one item. → Task 1 test.
4. **Unknown symbol / no results** → empty list with source statuses, 200. → Task 1 test.
5. **Repeated clicks** → served from cache within 10 minutes. → Task 1 test.

### Task 1: Backend aggregator + endpoint + Reddit key settings
Files: create `backend/app/providers/newsfeed.py`; modify `app/api.py`, `app/settings_schema.py` (type "text" for
`reddit.client_id`, `reddit.client_secret`), `app/defaults.yaml`; fixtures `tests/fixtures/news/*`; tests
`tests/providers/test_newsfeed.py`, `tests/test_api.py`.
Interfaces: `Item = {platform, source, title, text, url, published, author, tags}`; adapters
`(symbol, market, since: datetime) -> list[Item]`; `check_news(symbol, market, hours, now=None, adapters=None)
-> {symbol, market, hours, items, sources: [{name, platform, status, count, error}], fetched_at, cached}`.
Commit `feat: news check across platforms`.

### Task 2: Frontend News page + Check news button
Files: create `frontend/src/pages/News.tsx`, `components/NewsList.tsx`; modify `App.tsx` (route `/news`),
`AppShell.tsx` (nav "News", icon Newspaper), `pages/SignalDetail.tsx` (link "Check news"), `lib/api.ts`, `lib/types.ts`,
`components/admin/SettingsTab.tsx` (text field type); tests `pages/News.test.tsx`.
Commit `feat(ui): news page and check-news button`.

### Task 3: Docs, live check, push, review.
