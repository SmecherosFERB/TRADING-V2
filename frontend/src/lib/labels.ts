export const STATUS_LABEL: Record<string, string> = {
  confirmed: 'Confirmed',
  watch: 'Watch',
  no_buy: 'No buy',
}

export const SETUP_LABEL: Record<string, string> = {
  vcp: 'VCP',
  momentum_burst: 'Momentum burst',
  pullback: 'Trend pullback',
  high52: '52-week high breakout',
  gap_up: 'News gap (long)', breakdown: 'Breakdown (short)', failed_rally: 'Failed rally (short)',
  break_retest: 'Break & retest', break_retest_short: 'Break & retest (short)',
}

export const MARKET_LABEL: Record<string, string> = { stocks: 'US stocks', crypto: 'Crypto' }

export const ENTRIES_LABEL: Record<string, string> = {
  yes: 'Entries allowed',
  reduced: 'Reduced entries',
  no: 'No new entries',
}

export const CONFIDENCE_LABEL: Record<string, string> = {
  high: 'High confidence',
  medium: 'Medium confidence',
  low: 'Low confidence',
}

export const OUTCOME_LABEL: Record<string, string> = {
  pending: 'Waiting for entry',
  open: 'In progress',
  target: 'Target hit',
  stop: 'Stop hit',
  expired: 'Expired',
  not_triggered: 'Not triggered',
  trail: 'Trailing exit',
}

export const COMPONENT_LABEL: Record<string, string> = {
  breadth: 'Breadth',
  uptrend: 'Stocks in uptrend',
  trend: 'Index trend',
  distribution: 'Distribution days',
  vix: 'Volatility (VIX)',
  ftd: 'Follow-Through Day',
  btc_trend: 'BTC trend',
  alt_breadth: 'Altcoin breadth',
  dominance: 'BTC dominance',
  funding: 'Funding',
  drawdown_vol: 'Drawdown & volatility',
  momentum: 'Momentum',
}

export const BREAKDOWN_LABEL: Record<string, string> = {
  setup: 'Setup quality',
  relative_strength: 'Relative strength',
  history: 'History',
  liquidity: 'Liquidity',
  regime: 'Market regime',
  sentiment: 'Sentiment',
}

export const BREAKDOWN_MAX: Record<string, number> = {
  setup: 30, relative_strength: 20, history: 25, liquidity: 10, regime: 15, sentiment: 10,
}

export const CHECK_LABEL: Record<string, string> = {
  new_high: 'Close above the 52-week high',
  volume_expansion: 'Above-average volume',
  strong_close: 'Close near the high of the day',
  uptrend: '50-day average above 200-day',
  sma50_rising: '50-day average rising',
  above_sma200: 'Price above 200-day average',
  ema_touch: 'Touched EMA 20/50',
  reversal_candle: 'Reversal candle',
  real_pullback: 'Pullback of at least 5%',
  not_too_deep: 'Pullback not too deep',
  above_sma20: 'Close above 20-day average',
  big_gap: 'Big gap up',
  volume_surge: 'Very high volume',
  holds_gap: 'Holds the gap into the close',
  new_low: 'Close below the 52-week low',
  weak_close: 'Close near the low of the day',
  downtrend: '50-day average below 200-day',
  sma50_falling: '50-day average falling',
  below_sma200: 'Price below 200-day average',
  bearish_candle: 'Bearish candle',
  real_rally: 'Rally of at least 5%',
  broke_out: 'Broke the 50-day level on volume',
  moved_away: 'Moved at least 3% away after the break',
  retest_touch: 'Came back to the broken level',
  holds_level: 'Held the level (closed back beyond it)',
  no_failure: 'No failed break before the retest',
  first_retest: 'First retest',
  trend: 'With the 200-day trend',
  retest_candle: 'Retest day closes in the trade’s direction',
  trend_template: 'Minervini trend template',
  contractions: 'Shrinking contractions',
  tight_last: 'Tight last contraction',
  near_pivot: 'Near the pivot',
  volume_dry_up: 'Volume drying up in the base',
  big_move: 'Big one-day gain',
  tight_base: 'Tight base beforehand',
}

/** The assets the portfolios trade. */
export const ASSET_NAME: Record<string, string> = {
  SPY: 'US stocks', EFA: 'International stocks', EEM: 'Emerging markets', TLT: 'Long bonds', IEF: 'Medium bonds',
  GLD: 'Gold', DBC: 'Commodities', VNQ: 'Real estate', BIL: 'T-bills (interest)', BTC: 'Bitcoin', ETH: 'Ethereum',
}
