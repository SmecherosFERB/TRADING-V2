import type { Portfolios } from '../lib/types'

/** A sample /api/portfolios answer for tests. */
export const PORTFOLIOS: Portfolios = {
  momentum: {
    stocks: { available: true, enabled: true, budget: 25000, as_of: '2026-12-09', rebalanced_on: '2026-11-30', next_rebalance: '2099-12-31',
      market_ok: true, market_ok_today: true, cash: false,
      holdings: [{ symbol: 'NVDA', score: 0.85, weight: 0.5, amount: 12500, close: 140, qty: 89.3 },
        { symbol: 'APP', score: 0.62, weight: 0.5, amount: 12500, close: 300, qty: 41.7 }],
      preview: [{ symbol: 'NVDA', score: 0.9, new: false }, { symbol: 'PLTR', score: 0.7, new: true }],
      settings: { capital_pct: 25, holdings: 2, lookback_days: 252, skip_days: 21, rebalance: 'monthly', market_filter: true },
      live: { started_on: '2026-10-01', decisions: 2, days: 69, verdict: 'too_early', total_return: 0.042, benchmark_return: 0.018,
        max_drawdown: -0.05, benchmark: 'SPY', points: [], benchmark_points: [], holdings: {} } },
    crypto: { available: true, enabled: true, budget: 10000, next_rebalance: '2099-12-13', cash: true, holdings: [], preview: [],
      settings: { capital_pct: 10, holdings: 5, lookback_days: 28, skip_days: 0, rebalance: 'weekly', market_filter: true } },
    stocks_research: { supported: false, older_cagr: 0.138, recent_cagr: 0.571, universe_older_cagr: 0.162, universe_recent_cagr: 0.279, max_dd: -0.51 },
    crypto_research: { supported: true, older_cagr: 1.193, recent_cagr: 0.071, universe_older_cagr: 0.64, universe_recent_cagr: -0.111, max_dd: -0.768 },
  },
  trend: { available: true, enabled: true, budget: 30000, rebalanced_on: '2026-11-30', next_rebalance: '2099-12-31', invested: 12000,
    capital_pct: 30, sma_days: 200,
    live: { started_on: null, decisions: 0, days: 0, verdict: 'not_started', total_return: null, benchmark_return: null,
      max_drawdown: null, benchmark: 'equal-weight buy & hold', points: [], benchmark_points: [], holdings: {} },
    assets: [{ symbol: 'SPY', close: 600, sma: 550, above_now: true, held: true, weight: 0.2, amount: 6000, qty: 10, as_of: '2026-12-09' },
      { symbol: 'TLT', close: 85, sma: 90, above_now: false, held: false, weight: 0, amount: 0, qty: 0, as_of: '2026-12-09' },
      { symbol: 'GLD', close: 300, sma: 290, above_now: true, held: false, weight: 0, amount: 0, qty: 0, as_of: '2026-12-09' }],
    research: { supported: false, older_sharpe: 0.81, recent_sharpe: 0.6, bh_older_sharpe: 0.68, bh_recent_sharpe: 0.86, max_dd: -0.164, bh_max_dd: -0.375, cagr: 0.074, bh_cagr: 0.102 } },
  crypto_trend: { available: true, enabled: true, budget: 10000, rebalanced_on: '2026-12-06', next_rebalance: '2099-12-13', invested: 5000,
    capital_pct: 10, lookback_days: 28,
    live: { started_on: null, decisions: 0, days: 0, verdict: 'not_started', total_return: null, benchmark_return: null,
      max_drawdown: null, benchmark: 'equal-weight buy & hold', points: [], benchmark_points: [], holdings: {} },
    assets: [{ symbol: 'BTC', close: 95000, held: true, weight: 0.5, amount: 5000, qty: 0.0526, return_then: 0.08, return_now: 0.05, as_of: '2026-12-09' },
      { symbol: 'ETH', close: 3000, held: false, weight: 0, amount: 0, qty: 0, return_then: -0.04, return_now: 0.02, as_of: '2026-12-09' }],
    research: { supported: true, older_sharpe: 1.35, recent_sharpe: 0.95, bh_older_sharpe: 0.88, bh_recent_sharpe: 0.28, max_dd: -0.745, bh_max_dd: -0.878, cagr: 0.615, bh_cagr: 0.281 } },
}
