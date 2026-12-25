import type { Backup, PortfolioFills, PortfolioTrades, LivePortfolio, AccountEquity, AccountTest, Expect, JournalCheck, Readiness, AdminField, AlpacaResult, AlpacaSlippage, AlpacaStatus, Bar, CatalystEvent, PortfolioRisk, Portfolios, StrategyPerf, ProBot, ProBrain, ProBreakdown, ProPreset, ProTest, YourTrades, ProStats, ProTrade, CatalystEventIn, DataQuality, Health, Look, Undervalued, Valuation, ValueRegion, SymbolHit, ComingUp, TapePrice, NewsCheck, Performance, Position, PositionsResp, TrackedTrade, Validation, Insiders, LogRow, Regime, RunsInfo, Settings, Signal, Stats, SystemInfo, Trial } from './types'

export class ApiError extends Error {
  status: number
  detail: unknown
  constructor(status: number, message: string, detail?: unknown) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  })
  if (r.status === 401) {                    // a password was set, or the login ended: the server answers with the login page
    const last = Number(sessionStorage.getItem('tv2-login') ?? 0)
    if (Date.now() - last > 10_000) { sessionStorage.setItem('tv2-login', String(Date.now())); location.reload() }
  }
  if (!r.ok) {
    let msg = r.statusText
    let detail: unknown
    try {
      const body = await r.json()
      detail = body.detail
      msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch { /* keep statusText */ }
    throw new ApiError(r.status, msg, detail)
  }
  return r.json() as Promise<T>
}

const qs = (p: Record<string, string | undefined>) => {
  const e = Object.entries(p).filter(([, v]) => v)
  return e.length ? `?${new URLSearchParams(e as [string, string][])}` : ''
}

export const getHealth = () => req<Health>('/health')
export const getPortfolioRisk = () => req<PortfolioRisk>('/portfolio/risk')
export const getAlpacaStatus = () => req<AlpacaStatus>('/alpaca/status')
export const sendAlpacaBuys = () => req<{ results: AlpacaResult[] }>('/alpaca/send', { method: 'POST' })
export const sendAlpacaPortfolios = () => req<{ results: { key: string; symbol: string; side: string; qty: string; status: string; reason?: string }[] }>('/alpaca/portfolios/send', { method: 'POST' })
export const syncAlpacaFills = () => req<{ opened: number; closed: number; slippage: AlpacaSlippage }>('/alpaca/sync', { method: 'POST' })
const proBot = (bot: string) => `/pro/bots/${encodeURIComponent(bot)}`
export const getProBrain = (bot: string) => req<ProBrain>(`${proBot(bot)}/brain`)
export const getProEnabled = () => req<{ enabled: boolean }>('/pro/enabled')
export const getProBreakdown = (bot: string) => req<ProBreakdown>(`${proBot(bot)}/breakdown`)
export const getProTrades = (bot: string) => req<{ trades: ProTrade[]; stats: ProStats }>(`${proBot(bot)}/trades`)
export const getProBots = () => req<ProBot[]>('/pro/bots')
export const getProPresets = () => req<ProPreset[]>('/pro/presets')
export const getProTest = () => req<ProTest>('/pro/test')
export const createProBot = (b: { name: string; preset: string; copy_from?: string }) =>
  req<ProBot>('/pro/bots', { method: 'POST', body: JSON.stringify(b) })
export const patchProBot = (bot: string, p: { name?: string; enabled?: boolean }) =>
  req<ProBot>(proBot(bot), { method: 'PATCH', body: JSON.stringify(p) })
export const deleteProBot = (bot: string) => req<{ deleted: string }>(proBot(bot), { method: 'DELETE' })
export const getPortfolios = () => req<Portfolios>('/portfolios')
export const getPortfolioTrades = () => req<PortfolioTrades>('/portfolios/trades')
export const placePortfolioTrades = (b: PortfolioFills) => req<{ recorded: number }>('/portfolios/trades', { method: 'POST', body: JSON.stringify(b) })
export const undoPortfolioTrades = () => req<{ removed: number }>('/portfolios/trades/last', { method: 'DELETE' })
export const getStrategyPerformance = () => req<{ strategies: StrategyPerf[]; account?: LivePortfolio; min_trades: number; min_days: number }>('/strategies/performance')
export const getRegime = () => req<Record<'stocks' | 'crypto', Regime | null>>('/regime')
export const getSignals = (p: { market?: string; status?: string; date?: string } = {}) =>
  req<Signal[]>(`/signals${qs(p)}`)
export const getSignal = (id: number | string) => req<Signal>(`/signals/${id}`)
export const getInsiders = (id: number | string) => req<Insiders>(`/signals/${id}/insiders`)
export const getBars = (id: number | string, days = 250) => req<Bar[]>(`/signals/${id}/bars?days=${days}`)
export const getStats = (p: { market?: string; setup?: string } = {}) => req<Stats>(`/stats${qs(p)}`)
export const getRuns = () => req<RunsInfo>('/runs')
export const startRun = (market: string) => req<{ started: boolean }>(`/runs/${market}`, { method: 'POST' })
export const getSettings = () => req<Settings>('/settings')
export const putSettings = (patch: Partial<Settings>) =>
  req<Settings>('/settings', { method: 'PUT', body: JSON.stringify(patch) })

export interface LogParams { level?: string; market?: string; run_id?: string; q?: string; before_id?: string; limit?: string }
export const getLogs = (p: LogParams = {}) => req<LogRow[]>(`/admin/logs${qs({ ...p })}`)
export const logsExportUrl = (p: LogParams = {}) => `/api/admin/logs/export${qs({ ...p })}`
export const getAdminSettings = () => req<AdminField[]>('/admin/settings')
export const putAdminSettings = (patch: Record<string, unknown>) =>
  req<AdminField[]>('/admin/settings', { method: 'PUT', body: JSON.stringify(patch) })
export const resetAdminSetting = (key: string) => req<AdminField[]>(`/admin/settings/${encodeURIComponent(key)}`, { method: 'DELETE' })
/** General settings back to defaults; every strategy keeps its own (Admin → Strategies has a reset per strategy). */
export const resetAllAdminSettings = () => req<AdminField[]>('/admin/settings?keep_strategies=true', { method: 'DELETE' })
export const getAccess = () => req<{ password: boolean }>('/access')
export const setPassword = (body: { new: string; current: string }) => req<{ password: boolean }>('/access/password', { method: 'POST', body: JSON.stringify(body) })
export const getBackups = () => req<{ backups: Backup[] }>('/admin/backups')
export const makeBackup = () => req<{ name: string }>('/admin/backups', { method: 'POST' })
export const restoreBackup = (file: File) => req<{ undo: string }>('/admin/backups/restore', { method: 'POST', body: file, headers: { 'Content-Type': 'application/zip' } })
export const backupUrl = (name: string) => `/api/admin/backups/${encodeURIComponent(name)}`
export const getSystem = () => req<SystemInfo>('/admin/system')
export const recomputeSetupStats = (market: string) =>
  req<{ started: boolean }>(`/admin/setup-stats/recompute?market=${market}`, { method: 'POST' })
export const signalExportUrl = (id: number | string) => `/api/signals/${id}/export.md`
export const getEvents = (p: { symbol?: string; market?: string; upcoming?: boolean } = {}) =>
  req<CatalystEvent[]>(`/events${qs({ symbol: p.symbol, market: p.market, upcoming: p.upcoming ? '1' : undefined })}`)
export const addEvent = (e: CatalystEventIn) => req<CatalystEvent>('/events', { method: 'POST', body: JSON.stringify(e) })
export const deleteEvent = (id: number) => req<{ deleted: number }>(`/events/${id}`, { method: 'DELETE' })
export const getDataQuality = (market: string) => req<DataQuality>(`/admin/data-quality?market=${market}`)
export const getPerformance = (p: { market?: string; setup?: string } = {}) => req<Performance>(`/stats/performance${qs(p)}`)
export const reportUrl = (p: { market?: string; setup?: string } = {}) => `/api/stats/report.html${qs(p)}`
export const getValidation = (market: string) => req<Validation>(`/stats/validation?market=${market}`)
export const getPositions = () => req<PositionsResp>('/positions')
export const addMoney = (on: string, amount: number) => req<{ capital: number }>('/account/money', { method: 'POST', body: JSON.stringify({ on, amount }) })
export const removeMoney = (id: number) => req<{ capital: number }>(`/account/money/${id}`, { method: 'DELETE' })
export const getAccountEquity = () => req<AccountEquity>('/account/equity')
export const getAccountTest = () => req<AccountTest>('/account/test')
export const getExpect = (start: number, monthly: number, years: number, kept: number) =>
  req<Expect>(`/account/expect?start=${start}&monthly=${monthly}&years=${years}&market_pct=${kept}`)
export const getJournalCheck = () => req<JournalCheck>('/journal/verify')
export const getTrial = () => req<Trial>('/trial')
export const getReadiness = () => req<Readiness>('/readiness')
export const sendTestAlert = () => req<{ sent: boolean }>('/alerts/test', { method: 'POST' })
export const getYourTrades = () => req<YourTrades>('/account/trades')
export const tradesCsvUrl = '/api/account/trades.csv'
export const journalCsvUrl = '/api/journal.csv'
export const addPosition = (b: { signal_id: number; entry: number; qty: number; opened_at: string; note?: string }) =>
  req<Position>('/positions', { method: 'POST', body: JSON.stringify(b) })
export const updateStop = (id: number, stop: number) => req<Position>(`/positions/${id}`, { method: 'PATCH', body: JSON.stringify({ stop }) })
export const closePosition = (id: number, exit_price: number, closed_at: string) =>
  req<Position>(`/positions/${id}/close`, { method: 'POST', body: JSON.stringify({ exit_price, closed_at }) })
export const dismissAlert = (id: number, alertId: number) =>
  req<{ dismissed: number }>(`/positions/${id}/alerts/${alertId}/dismiss`, { method: 'POST' })
export const deletePosition = (id: number) => req<{ deleted: number }>(`/positions/${id}`, { method: 'DELETE' })
export const getTrackedTrades = (p: { market?: string; setup?: string } = {}) => req<TrackedTrade[]>(`/stats/trades${qs(p)}`)
export const findSymbols = (q: string) => req<SymbolHit[]>(`/look/search?q=${encodeURIComponent(q)}`)
export const getComing = () => req<ComingUp[]>('/coming')
export const getTape = () => req<TapePrice[]>('/look/tape')
export const getUndervalued = (region: ValueRegion, place = '') => req<Undervalued>(`/value?region=${region}${place && `&place=${encodeURIComponent(place)}`}`)
export const getValuation = (symbol: string) => req<Valuation>(`/value/${encodeURIComponent(symbol)}`)
export const getLook = (market: string, symbol: string) => req<Look>(`/look/${market}/${encodeURIComponent(symbol)}`)
export const getNewsCheck = (market: string, symbol: string, hours: number) =>
  req<NewsCheck>(`/news/${market}/${encodeURIComponent(symbol)}?hours=${hours}`)
