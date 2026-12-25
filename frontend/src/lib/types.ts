export type Market = 'stocks' | 'crypto'
export type Status = 'confirmed' | 'watch' | 'no_buy'

export interface RegimeComponent { score: number | null; weight: number; detail: string }
export interface Regime {
  market: Market
  as_of: string
  score: number
  zone: string
  exposure_ceiling: number
  entries: 'yes' | 'reduced' | 'no'
  confidence: 'high' | 'medium' | 'low'
  components: Record<string, RegimeComponent>
}

export interface OddsCase { signal_date: string; state: string; r: number }
export interface Odds {
  n: number
  win_rate: number | null
  avg_r: number | null
  expectancy: number | null
  low_sample: boolean
  not_triggered: number
  cases: OddsCase[]
  mc_target_first: number | null
  bucket?: 'all' | 'bull' | 'bear' | null
}

export interface Outcome {
  state: string
  entry_date: string | null
  entry_price: number | null
  exit_date: string | null
  exit_price: number | null
  r: number | null
  mfe_r: number | null
  mae_r: number | null
  bars_held: number | null
  updated_at: string | null
}

export interface NewsItem { title: string; link: string; source: string; published: string; tags: string[] }
export interface SentimentInfo {
  bullish_pct: number | null
  tagged: number
  msgs_per_hour: number | null
  baseline: number | null
  crowded: boolean
  label: string
}
export interface SignalContext {
  earnings_date: string | null
  earnings_in_days: number | null
  news: NewsItem[]
  sentiment: SentimentInfo | null
  vetoed: boolean
  unavailable: string[]
  filings?: Filing[]
  shelf?: Filing[]
}

export interface Filing { form: string; filed: string; period: string | null }

export interface Signal {
  name?: string | null   // full company / coin name
  id: number
  run_id: number
  market: Market
  symbol: string
  setup: string
  signal_date: string
  status: Status
  score: number
  breakdown: Record<string, number>
  score_max?: Record<string, number>   // points each part can earn under the current weights for this market
  entry_type: 'next_open' | 'buy_stop'
  entry: number
  stop: number
  target_2r: number
  target_3r: number
  qty: number
  risk_amount: number
  position_value: number
  odds_symbol: Odds
  odds_setup: Odds | null
  checks: Record<string, boolean>
  reasons: string[]
  created_at: string
  outcome: Outcome | null
  context: SignalContext | null
  vetoed: boolean
  sizing?: { capital: number; risk_pct: number; effective_risk_pct: number; exposure_ceiling: number; entries: string } | null
  action?: ActionKind
  action_now?: ActionNow
  direction?: Direction
  exit_mode?: string
  odds_used?: Odds | null
  position?: Position | null
  insights?: {
    winrate_ci_symbol: [number, number] | null
    winrate_ci_setup: [number, number] | null
    expectancy_ci_symbol: [number, number] | null
    warnings: { code: string; text: string }[]
  }
  plan_now?: { qty: number; risk_amount: number; position_value: number; effective_risk_pct: number; capital: number; risk_pct: number }
  costs_now?: { fees_usd: number; fx_usd: number; trading_usd: number; total_usd: number; total_pct: number | null }   // U5
}

export interface Bar { time: string; open: number; high: number; low: number; close: number; volume: number }

export interface Agg { n: number; wins: number; win_rate: number | null; expectancy: number | null; avg_r: number | null }
export interface Stats {
  overall: Agg & { not_triggered: number; open: number }
  by_setup: Record<string, Agg>
  by_market: Record<string, Agg>
  by_zone: Record<string, Agg>
  by_status: Record<string, Agg>
  by_veto: Record<'vetoed' | 'not_vetoed', Agg>
  equity: { date: string; cum_r: number }[]
}

export interface Run {
  id: number
  market: Market
  started_at: string
  finished_at: string | null
  status: 'running' | 'ok' | 'failed'
  session_date: string
  summary: Record<string, unknown> | null
}
export interface Source { name: string; ok: boolean; last_success: string | null; last_error: string | null }
export interface RunsInfo { runs: Run[]; running: Record<Market, boolean>; progress?: Partial<Record<Market, { done: number; total: number }>>; sources: Source[] }

export interface Settings {
  capital: number
  risk_pct: number
  watchlist_stocks: string[]
  watchlist_crypto: string[]
  setup_done?: boolean   // the questions before the first list of trades were answered
}

export interface Health { ok: boolean; demo: boolean }

export interface LogRow {
  id: number
  ts: string
  level: 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL'
  logger: string
  message: string
  market: Market | null
  run_id: number | null
  traceback: string | null
}

export interface AdminField {
  key: string
  group: string
  strategy?: string   // set: this field belongs to one strategy and is shown only in its drawer
  section?: string    // the drawer section (Strategy, Entry rules, Risk & size, Exits, Portfolio…)
  label: string
  help: string
  type: 'int' | 'float' | 'bool' | 'time' | 'choice' | 'text'
  choices?: string[]
  secret?: boolean
  min: number | null
  max: number | null
  unit: string
  value: number | boolean | string
  default: number | boolean | string
  overridden: boolean
}

export interface Backup { name: string; at: string; kind: 'daily' | 'manual' | 'before-restore'; bytes: number }
export interface SystemInfo {
  version: string
  data_dir_bytes: number
  db_bytes: number
  cached_symbols: Record<Market, number>
  setup_stats_updated: Record<Market, string | null>
  next_runs: Record<'stocks' | 'crypto' | 'catch_up', string | null>
  running: Record<Market, boolean>
  setup_stats_counts?: Record<string, Record<string, Record<string, number>>>
}

export interface InsiderTrade { insider: string; relation: string; date: string; type: string; shares: number; price: number | null; open_market?: boolean; planned?: boolean }
export interface Insiders {
  summary: { buys_3m: number; sells_3m: number; buys_12m: number; sells_12m: number; net_shares_3m: number; net_shares_12m: number }
  trades: InsiderTrade[]
}

export type EventKind = 'clinical' | 'conference' | 'regulatory' | 'other'
export interface CatalystEvent { id: number; market: Market; symbol: string; day: string; kind: EventKind; note: string; block: boolean; created_at?: string }
export type CatalystEventIn = Omit<CatalystEvent, 'id' | 'created_at'>

export interface DataIssue { run_id: number; symbol: string; check: string; severity: 'error' | 'warning'; detail: string; first_date: string | null }
export interface DataQuality { run_id: number | null; issues: DataIssue[] }

export interface Performance {
  enough: boolean; n: number
  total_return?: number | null; max_drawdown?: number | null; sharpe?: number | null; sortino?: number | null
  profit_factor?: number | null; win_streak?: number; loss_streak?: number; best_r?: number; worst_r?: number
  monthly?: { month: string; ret: number }[]
}

export interface PeriodAgg { n: number; win_rate: number | null; win_ci: [number, number] | null; expectancy: number | null; expectancy_ci: [number, number] | null }
export interface CalBucket { bucket: string; n: number; predicted: number; actual: number; ci: [number, number] | null }
export interface SetupValidation {
  periods: { cutoff: string; older: PeriodAgg; recent: PeriodAgg } | null
  calibration: CalBucket[]; n_trades: number; updated_at: string | null; live: PeriodAgg
}
export interface Validation { setups: Record<string, SetupValidation>; live_calibration: CalBucket[]; recent_years: number }

export type ActionKind = 'buy' | 'buy_half' | 'short' | 'short_half' | 'wait' | 'skip' | 'expired'
export type Direction = 'long' | 'short'
export interface ActionNow { action: ActionKind; qty: number; risk_amount: number; reasons: string[]; watch_only?: boolean }
export interface PositionAlert { id: number; kind: string; key: string; level: 'sell' | 'review'; text: string; created_at: string; dismissed: boolean }
export interface Position {
  name?: string | null   // full company / coin name
  id: number; signal_id: number; market: Market; symbol: string; setup: string; sector: string | null
  opened_at: string; entry: number; qty: number; initial_stop: number; stop: number; target: number | null
  status: 'open' | 'closed'; closed_at: string | null; exit_price: number | null; note: string | null
  direction?: Direction; exit_mode?: string
  alerts: PositionAlert[]; r_now: number | null; pnl_now: number | null; days_held: number; last: number | null; last_date: string | null
}
export interface PositionsResp {
  open: Position[]; closed: Position[]
  summary: { n: number; win_rate: number | null; avg_r: number | null; total_pnl: number }
  risk: { open_risk: number; open_risk_pct: number; max_pct: number; positions: number; max_positions: number }
  cash?: { free: number; portfolio_pct: number; check: boolean }   // one cash budget (design 2026-12-12, U1)
}

export interface TrackedTrade {
  name?: string | null   // full company / coin name
  id: number; market: Market; symbol: string; setup: string; signal_date: string; status: string; action: ActionKind
  score: number; entry_type: string; entry: number; stop: number; target_2r: number
  state: 'pending' | 'open' | 'target' | 'stop' | 'expired' | 'not_triggered' | 'trail'
  entry_date: string | null; entry_price: number | null; exit_date: string | null; exit_price: number | null
  r: number | null; bars_held: number | null; direction?: Direction; exit_mode?: string
}

export type FeedPlatform = 'news' | 'reddit' | 'stocktwits' | 'hn'
export interface FeedItem {
  platform: FeedPlatform; source: string; title: string; text: string; url: string; published: string
  author: string | null; tags: string[]; also_in: string[]
}
export interface SymbolHit { symbol: string; market: Market; name: string; kind: 'Stock' | 'Fund' | 'Coin'; where: string | null }
/** One price on the strip at the top; `look`: the US fund a European one stands for */
export interface TapePrice { symbol: string; market: Market; look: string; price: number; change: number }
export interface ComingUp { on: string; kind: 'check' | 'closed' | 'short' | 'event'; title: string; detail: string }
/** One company next to all the others (/api/value). Shares are of what the whole company costs; a check is null when it isn't asked of its kind. */
export interface CompanyValue {
  symbol: string; name: string; sector: string; industry: string; country: string; place: string; currency: string; price: number; worth: number; cheap: number | null; cheap_in_sector: number | null
  sound: boolean; rising: boolean; listed: number | null; operating_yield: number | null; cash_yield: number | null; profit_yield: number | null; book_yield: number | null
  peers: string; peer_price: number | null; dividend: number | null; year: number | null; debt_years: number | null; piotroski: number | null
  sales_growth: number | null; on_assets: number | null; checks: Record<string, boolean | 'unknown' | null>; notes: string[]
}
export type ValueRegion = 'us' | 'europe'
export type Valuation = CompanyValue & { as_of: string; region: ValueRegion; compared: number; checks_named: Record<string, string> }
type EuropeTest = Record<'cheap' | 'market', { year: number; sharpe: number; worst: number }>
type ValueTest = Record<'cheap' | 'profitable' | 'strong_too' | 'market', { year: number; sharpe: number; worst: number }>
export interface Undervalued {
  as_of: string; region: ValueRegion; places: string[]; compared: number; sound: number; checks: Record<string, string>; rows: CompanyValue[]
  test: { from: string; to: string; source: string; periods: Record<string, ValueTest>; whole: ValueTest; recent: ValueTest & { from: string }; ahead: Record<'cheap' | 'profitable' | 'strong_too', Record<string, number>>
    europe: { from: string; to: string; periods: Record<string, EuropeTest>; whole: EuropeTest; ahead: number } }
  followed: { lists: { month: string; on: string; stocks: number; priced: number; made: number | null; beside: number | null; symbols: { symbol: string; name: string; made: number | null }[] }[]; ahead: number; of: number; judged_after: number; beside: string }
}
/** Any stock or coin in plain numbers (/api/look) */
export interface Look {
  symbol: string; market: Market; currency: string; grown_in: string; name: string | null; live: { price: number; at: string } | null
  price: number; on: string; change: number; since: string; days: number
  returns: Record<'1' | '3' | '6' | '12', number | null>
  average_200: number | null; high_52w: number; low_52w: number
  day: { usual: number; worst: number }
  worst_fall: { depth: number; from: string; to: string; now: number }
  spy: { wild: number | null; together: number | null; grown: Partial<Record<'1' | '5' | '10', { own: number; spy: number }>>; worst_fall: number } | null
  bars: Bar[]
  app: { holds: { portfolio: string; value: number }[]; position: boolean; signal: { id: number; setup: string; signal_date: string } | null
    scanned: boolean; watched: boolean; can_watch: boolean; can_hold: string[] }
}
export interface NewsCheck {
  symbol: string; market: Market; hours: number; name: string | null; items: FeedItem[]
  sources: { name: string; platform: FeedPlatform; status: 'ok' | 'unavailable'; count: number; error: string | null }[]
  fetched_at: string; cached: boolean
}

export interface MomentumHolding { symbol: string; score: number; weight: number; amount: number; close: number; qty: number }
export interface MomentumMarket {
  available: boolean; enabled: boolean; budget?: number; as_of?: string; rebalanced_on?: string; next_rebalance?: string
  market_ok?: boolean | null; market_ok_today?: boolean | null; cash?: boolean
  holdings?: MomentumHolding[]; preview?: { symbol: string; score: number; new: boolean }[]
  exposure?: number; vol_target?: number | null; basket_vol?: number | null   // volatility brake (design 2026-12-11)
  settings?: { capital_pct: number; holdings: number; lookback_days: number; skip_days: number; rebalance: string; market_filter: boolean }
}
export interface CryptoTrendAsset { symbol: string; close: number; held: boolean; weight: number; amount: number; qty: number
  return_then: number | null; return_now: number; as_of: string }
type BrakeResearch = { supported: boolean; target: number; max_dd: number; off_max_dd: number; older_sharpe: number; off_older_sharpe: number
  recent_sharpe: number; off_recent_sharpe: number }
/** Core book asset; `trend` = the share of the 1/3/6/12-month returns that are positive (null for T-bills). */
export interface CoreAsset { symbol: string; market: 'stocks' | 'crypto'; close: number; held: boolean; weight: number; weight_next: number
  trend: number | null; amount: number; qty: number; as_of: string }
export interface LivePortfolio {
  started_on: string | null; decisions: number; days: number; verdict: 'not_started' | 'too_early' | 'ahead' | 'behind'
  total_return: number | null; benchmark_return: number | null; max_drawdown: number | null; benchmark: string
  points: { date: string; value: number }[]; benchmark_points: { date: string; value: number }[]; holdings: Record<string, number>
}
export interface StrategyPerf {
  id: string; name: string; kind: 'signals' | 'portfolio'; enabled: boolean
  verdict: 'not_started' | 'too_early' | 'making_money' | 'losing' | 'ahead' | 'behind'
  live: LivePortfolio | {
    n: number; wins: number; win_rate: number | null; expectancy: number | null; avg_r: number | null; total_r: number
    max_drawdown_r: number; open: number; first_signal: string | null; points: { date: string; cum_r: number }[]
  }
  positions?: { n: number; win_rate: number | null; avg_r: number | null; total_pnl: number }
  /** health check (design 2026-12-12, U4): signal strategies per market; portfolios get a warning */
  health?: Record<'stocks' | 'crypto', { status: 'ok' | 'paused' | 'too_early'; n: number; live_r: number | null
    backtest_r: number | null; reason: string | null; pause_on: boolean }>
  warning?: string | null
  /** signal strategies: does the app put money on it, and do its signals beat random picks of the same day? */
  money?: boolean
  chance?: Record<'stocks' | 'crypto', Chance>
}
export interface ChanceResult { n: number; signal_r: number | null; random_r: number | null; t: number | null }
export interface Chance { live: ChanceResult & { verdict: 'too_early' | 'beats_chance' | 'no_better' }; backtest: ChanceResult | null; money: boolean; needed: number }
/** GET /api/portfolios/trades: what each rebalance asks you to trade, and what you confirmed. */
/** `europe`: the London line of a European fund; `stands_for` is the US fund whose place it takes. */
export interface PortfolioOrder { key: string; portfolio: string; symbol: string; market: Market | 'europe'; side: 'buy' | 'sell'; qty: number
  price: number | null; amount: number | null; rebalance: string; live_at: string | null
  stands_for?: string | null; name?: string | null; isin?: string | null }
/** What a minimum fee per order costs the Core book in a year; `wide`: with fewer, larger trades. */
export interface YearlyFees { per_order: number; band_pct: number; orders: number; usd: number; pct: number | null
  wide: { band_pct: number; orders: number; usd: number; pct: number | null } | null
  /** The Core book follows the simple 60/40: about one order a year. */
  simple?: boolean
  /** Per period, a year after this fee: the Core book and a plain 60/40 set back once a year. */
  mix?: { period: string; book: number; mix: number; book_drop: number; mix_drop: number }[] }
export interface TradingHours { city: string; opens_at: string; closes_at: string; open: boolean; early: boolean }
export interface PortfolioTrades { simple?: boolean; fees?: YearlyFees | null; orders: PortfolioOrder[]; capital: number; money_waiting?: number; checked_next?: Record<string, string>; hours?: TradingHours; waiting?: string | null; funds?: 'us' | 'european'
  holdings: { key: string; portfolio: string; symbol: string; market: Market | 'europe'; qty: number; price: number; value: number | null; profit: number; stands_for?: string | null }[] }
export interface PortfolioFills { traded_on: string; fills: { key: string; symbol: string; side: 'buy' | 'sell'; qty: number; price: number }[] }
export interface Portfolios {
  momentum: { stocks: MomentumMarket & { live?: LivePortfolio }; crypto: MomentumMarket & { live?: LivePortfolio }
    stocks_research: { supported: boolean; older_cagr: number; recent_cagr: number; universe_older_cagr: number; universe_recent_cagr: number; max_dd: number }
    crypto_research: { supported: boolean; older_cagr: number; recent_cagr: number; universe_older_cagr: number; universe_recent_cagr: number; max_dd: number }
    stocks_brake_research?: BrakeResearch; crypto_brake_research?: BrakeResearch }
  core: { available: boolean; enabled: boolean; budget?: number; rebalanced_on?: string; next_rebalance?: string; invested?: number
    assets: CoreAsset[]; buy_as?: Record<string, string>; capital_pct: number; market_pct?: number; simple?: boolean; band?: number; live?: LivePortfolio
    research: { supported: boolean; older_sharpe: number; recent_sharpe: number; bh_older_sharpe: number; bh_recent_sharpe: number; max_dd: number; bh_max_dd: number; cagr: number; bh_cagr: number
      history?: { years: number; from: number; cagr: number; sharpe: number; max_dd: number; balanced_cagr: number; balanced_sharpe: number; balanced_max_dd: number; stocks_cagr: number; stocks_sharpe: number; stocks_max_dd: number } } }
  crypto_trend?: { available: boolean; enabled: boolean; budget?: number; rebalanced_on?: string; next_rebalance?: string; invested?: number
    assets: CryptoTrendAsset[]; capital_pct: number; lookback_days: number; live?: LivePortfolio
    research: { supported: boolean; older_sharpe: number; recent_sharpe: number; bh_older_sharpe: number; bh_recent_sharpe: number; max_dd: number; bh_max_dd: number; cagr: number; bh_cagr: number
      elsewhere?: { coins: number; from: number; cagr: number; max_dd: number; held_cagr: number; held_max_dd: number } } }
}

export interface PortfolioRisk {
  vol_pct: number; vol_with_buys_pct: number; days: number; missing: string[]
  positions: { symbol: string; weight: number; risk_share: number }[]
  candidates: { signal_id: number | null; symbol: string; with: string; corr: number; warn: boolean }[]
}

export interface ProTrade {
  id: string; symbol: string; interval: string; direction: number; leverage: number; entry_price: number; exit_price: number
  entry_time: number; exit_time: number; reason: string; trade_pnl: number; pnl_pct: number; manual: number
}
export interface ProGroupRow {
  key: string; n: number; wins: number; win_rate: number | null; total_pnl: number; avg_pnl: number | null; expectancy: number | null
  avg_win: number | null; avg_loss: number | null; breakeven_win_rate: number | null; profit_factor: number | null
  avg_r: number | null; n_r: number; small: boolean
}
export interface ProBreakdown {
  small_sample: number
  summary: Omit<ProGroupRow, 'key' | 'small'> & { total_fees: number; max_drawdown: number }
  groups: Record<'coin' | 'side' | 'hour' | 'reason' | 'confidence' | 'regime' | 'mode', ProGroupRow[]>
}
export interface AlpacaResult { signal_id: number; symbol: string; status: 'sent' | 'already sent' | 'skipped' | 'error'; reason?: string; order_id?: string; qty?: string; updated_at?: string }
export interface AlpacaStatus {
  enabled: boolean; configured: boolean; auto: boolean; paper: boolean; error: string | null
  account: { equity?: number; cash?: number; buying_power?: number; status?: string } | null
  positions: { symbol: string; qty: number; avg_entry_price: number; market_value: number; unrealized_pl: number }[]
  orders: { id: string; client_order_id: string; symbol: string; qty: string; side: string; type: string; status: string; stop_price: string | null; filled_avg_price: string | null; submitted_at: string }[]
  sent: AlpacaResult[]
  slippage?: AlpacaSlippage
  trade_portfolios?: boolean
  portfolios?: { holdings: { key: string; symbol: string; qty: number }[]; last_sent: Record<string, string>
    fills?: PortfolioFillRow[]; costs?: Record<'stocks' | 'crypto', { n: number; avg_pct: number | null }> }   // G7
}
export interface PortfolioFillRow { client_order_id: string; key: string; symbol: string; side: string; filled_qty: number; price: number | null
  filled_at: string | null; cost_pct: number | null }
/** Synced paper fills vs the plan's entry (design 2026-12-12, U6). */
export interface AlpacaSlippage { n: number; avg_pct: number | null; avg_r: number | null; suggested_cost: number | null }
export interface ProBrain { alive: boolean; seconds_ago: number | null; last_seen: string | null; info: Record<string, unknown> | null }
/** Every trade you recorded, newest first, at the prices you entered. */
export interface YourTrades {
  years: { year: number; trades: number; stocks: number; crypto: number }[]
  trades: { on: string; symbol: string; market: Market | 'europe'; source: string; side: string; units: number; price: number; amount: number; profit: number | null }[]
}
interface ProTestPart { trades: number; win_rate: number; avg_pct_of_notional: number; avg_pct_of_balance: number; t: number }
export interface ProTest { made: string; from: string; to: string; coins: string[]; passes: boolean
  timeframes: Record<string, { all: ProTestPart; to_2025: ProTestPart; '2026': ProTestPart; no_costs: ProTestPart
    days_to_half: { median: number; never_pct: number }; days_to_tenth: { median: number; never_pct: number } }> }
export interface ProPreset { id: string; label: string; description: string; coin: string; tf: string; start_balance: number }
export interface ProBot {
  id: string; name: string; preset: string; enabled: boolean; created_at: string
  coin?: string | null; tf?: string | null; running?: boolean; balance?: number | null
  position?: { symbol: string; direction: number } | null; brain?: ProBrain
  stats?: { n: number; win_rate: number | null; breakeven_win_rate: number | null; total_pnl: number; expectancy: number | null
    profit_factor: number | null; max_drawdown: number; total_fees: number }
  return_pct?: number | null; hold_pct?: number | null; hold_symbol?: string | null   // next to holding its coin since the day it started
}
export interface ProStats { n: number; wins: number; win_rate: number | null; total_pnl: number; avg_pnl: number | null; max_drawdown: number; profit_factor: number | null }

/** GET /api/account/equity: the account's value day by day, from the recorded positions. */
export interface AccountEquity {
  capital: number; value: number; change_day: number; change_day_pct: number
  open_pnl: number; realized_pnl: number; total_pnl: number; total_pct: number
  since: string | null; points: { d: string; v: number }[]
  positions_open: number; open_risk_pct: number
  start?: number; added?: number   // money before the first trade, and added (less taken out) since
  money?: { id: number; on: string; amount: number }[]
  spy?: { points: number[]; value: number; return_pct: number } | null   // the same money on the same days in SPY; one value per point
  plan?: { value: number; return_pct: number } | null       // the same money, had it followed the portfolios' own record
  currency?: string; own?: { currency: string; rate: number; rate_on: string; value: number; profit?: number; return_pct?: number; dollar_pct?: number } | null
  tax_pct?: number | null; after_tax_value?: number | null   // after-tax estimate on realised profit (U5)
  tax?: { stocks_pct: number; crypto_pct: number; amount: number }   // per market (2026-12-23, G3)
  contributions?: { id: number; symbol: string; market: string; status: "open" | "closed"; day_change: number; total: number; portfolio?: string }[]
}

/** GET /api/account/test: the whole-account backtest (scripts/account_lab.py; design 2026-12-12, U2). */
export interface PeriodStats { cagr: number | null; vol: number | null; sharpe: number | null; sortino: number | null
  max_drawdown: number | null; worst_year: number | null; best_year: number | null; days: number }
export interface SharpeRange { low: number; median: number; high: number }
export interface AccountTest {
  generated: string; point_in_time: boolean; start: string; end: string; recent_from: string; beats_spy: boolean
  deflated_sharpe: number; psr: number; trials: number; skipped_cash: number; taken: number
  rows: Record<string, { older: PeriodStats; recent: PeriodStats; all: PeriodStats }>
  monthly: Record<string, Record<string, number | null>>
  curve: { d: string; v: number }[]; spy_curve: { d: string; v: number }[]
  /** every number is the median over `n` random same-day signal orders; the ranges of the Sharpe and how often SPY was beaten */
  orders?: { n: number; older: SharpeRange; recent: SharpeRange; beat_spy_older: number; beat_spy_recent: number; recent_return_above_spy: number }
  signals?: { profit_factor: number | null; monte_carlo: { runs: number; median: number; worst_5pct: number; history: number } }   // G4
  robustness?: { robust: boolean; beat: number; runs: number; worst_sharpe: number; worst_dd: number
    variants: { name: string; sharpe: number; max_dd: number; cagr: number; beats: boolean }[] }   // G9
  edge?: { rolling: { windows: number; sharpe_share: number; return_share: number; years: number }
    bootstrap: { runs: number; p5: number; median: number; p95: number; share_above_zero: number } }   // G11
  above_bills?: Record<'account' | 'spy' | 'core', { older: number; recent: number; all: number }>   // Sharpe above T-bill interest
  cost_stress?: { multiple: number; beats_spy: boolean; sharpe_all: number; sharpe_recent: number; cagr: number }[]   // G12
}

/** GET /api/journal/verify: the tamper-proof signal journal (design 2026-12-23, G1). */
export interface JournalCheck { ok: boolean; n: number; first: string | null; broken_at: number | null; last: string | null; last_hash: string | null }

/** GET /api/readiness: the go-live checklist (design 2026-12-23, G8). */
export interface Readiness { ready: boolean; passed: number; required: number
  items: { id: string; label: string; ok: boolean; detail: string; required: boolean }[] }

/** The live trial: strategies traded in real time on paper, with no money on them. */
export interface TrialMember {
  id: 'intraday' | 'flows' | 'calm' | 'coins'; name: string; what: string; share: number; return: number; today: number
  holdings: { symbol: string; share: number; price: number }[]
  last: ({ day: string; at: string } & Record<string, number | string>) | null
  trades: number; backtest: { older: number; recent: number }
}
export interface TrialTrade { id: number; at: string; member: string; symbol: string; units: number; price: number; amount: number; reason: string }
export interface Trial {
  enabled: boolean; started_on: string | null; judged_on: string | null; days: number
  clock: { open: boolean; next: string | null }
  members: TrialMember[]
  stats: { return: number; max_drawdown: number; sharpe: number | null } | null
  backtest: { from: string; to: string; a_year: number; recent_a_year: number; older: number; recent: number; max_drawdown: number
    unseen: { from: string; days: number; return: number; sharpe: number; intraday_return: number; intraday_sharpe: number; spy_return: number } }
  alpaca: { on: boolean; trades: number; slippage: number | null; error: string | null }
  curve: { dates: string[]; trial: number[]; spy: number[] | null }
  decisions: { done: number; missed: number }
  trades: TrialTrade[]
}

export interface ExpectRange { bad: number; middle: number; good: number; lose: number; drop: number; drop_bad: number }
/** The range of ends for a starting sum and a monthly deposit. */
export interface Expect { years: number; paid: number; bills: number; bills_pct: number; from: string; to: string; fee?: number; plan: ExpectRange; mix?: ExpectRange; spy: ExpectRange }
