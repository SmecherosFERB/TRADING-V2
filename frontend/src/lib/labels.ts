export const STATUS_LABEL: Record<string, string> = {
  confirmed: 'Confirmat',
  watch: 'Urmărit',
  no_buy: 'Nu cumpăra',
}

export const SETUP_LABEL: Record<string, string> = {
  vcp: 'VCP',
  momentum_burst: 'Momentum burst',
  pullback: 'Pullback în trend',
  high52: 'Breakout maxim 52 săpt.',
}

export const MARKET_LABEL: Record<string, string> = { stocks: 'Acțiuni SUA', crypto: 'Crypto' }

export const ENTRIES_LABEL: Record<string, string> = {
  yes: 'Intrări permise',
  reduced: 'Intrări reduse',
  no: 'Fără intrări noi',
}

export const CONFIDENCE_LABEL: Record<string, string> = {
  high: 'Încredere ridicată',
  medium: 'Încredere medie',
  low: 'Încredere scăzută',
}

export const OUTCOME_LABEL: Record<string, string> = {
  pending: 'Așteaptă intrarea',
  open: 'În desfășurare',
  target: 'Țintă atinsă',
  stop: 'Stop atins',
  expired: 'Expirat',
  not_triggered: 'Neactivat',
}

export const COMPONENT_LABEL: Record<string, string> = {
  breadth: 'Breadth',
  uptrend: 'Acțiuni în uptrend',
  trend: 'Trend indici',
  distribution: 'Zile de distribuție',
  vix: 'Volatilitate (VIX)',
  ftd: 'Follow-Through Day',
  btc_trend: 'Trend BTC',
  alt_breadth: 'Breadth altcoins',
  dominance: 'Dominanță BTC',
  funding: 'Funding',
  drawdown_vol: 'Drawdown și volatilitate',
  momentum: 'Momentum',
}

export const BREAKDOWN_LABEL: Record<string, string> = {
  setup: 'Calitate setup',
  relative_strength: 'Forță relativă',
  history: 'Istoric',
  liquidity: 'Lichiditate',
  regime: 'Regim piață',
  sentiment: 'Sentiment',
}

export const BREAKDOWN_MAX: Record<string, number> = {
  setup: 30, relative_strength: 20, history: 25, liquidity: 10, regime: 15, sentiment: 10,
}

export const CHECK_LABEL: Record<string, string> = {
  new_high: 'Închidere peste maximul pe 52 de săptămâni',
  volume_expansion: 'Volum peste medie',
  strong_close: 'Închidere în partea de sus a zilei',
  uptrend: 'Media 50 peste media 200',
  sma50_rising: 'Media 50 în creștere',
  above_sma200: 'Preț peste media 200',
  ema_touch: 'Atingere EMA 20/50',
  reversal_candle: 'Lumânare de întoarcere',
  real_pullback: 'Retragere de cel puțin 5%',
  trend_template: 'Trend template Minervini',
  contractions: 'Contracții tot mai mici',
  tight_last: 'Ultima contracție strânsă',
  near_pivot: 'Aproape de pivot',
  volume_dry_up: 'Volum în scădere în bază',
  big_move: 'Creștere mare într-o zi',
  tight_base: 'Bază strânsă înainte',
}
