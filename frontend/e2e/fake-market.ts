import type { APIRequestContext, Page } from '@playwright/test'

type Params = Record<string, { drift: number; wave: number; vol?: number }>
const STEP: Record<string, number> = { '1m': 60e3, '3m': 180e3, '5m': 300e3, '15m': 900e3, '1h': 3600e3, '1d': 86400e3 }

/** Deterministic candles (Binance kline rows): each symbol has its own drift and noise, the same on every run. */
export function candles(symbol: string, interval: string, limit: number, params: Params) {
  const p = params[symbol] ?? { drift: 0, wave: 0.002 }
  const step = STEP[interval] ?? 300e3
  const end = Math.floor(Date.now() / step) * step
  let seed = [...symbol].reduce((a, c) => a + c.charCodeAt(0), 0) + (interval === '5m' ? 0 : 7)
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
  let price = 100
  const out: number[][] = []
  for (let i = 0; i < limit; i++) {
    const o = price
    price = price * (1 + p.drift + (rnd() - 0.5) * p.wave)
    out.push([end - (limit - 1 - i) * step, o, Math.max(o, price) * 1.001, Math.min(o, price) * 0.999, price,
      1000 + rnd() * 500 + (i === limit - 1 ? (p.vol ?? 0) : 0)])
  }
  return out
}

/** SOL rises (BUY), ETH falls, BTC drifts sideways. */
export const MARKET: Params = {
  SOLUSDT: { drift: 0.004, vol: 2000, wave: 0.002 },
  ETHUSDT: { drift: -0.003, vol: 2000, wave: 0.002 },
  BTCUSDT: { drift: 0, wave: 0.002 },
}

/** Binance answers with the fake candles; Bybit is down; no real exchange is reached. */
export async function fakeExchanges(page: Page, params: Params = MARKET) {
  await page.route('https://api.binance.com/**', (r) => {
    const u = new URL(r.request().url())
    const sym = u.searchParams.get('symbol') ?? 'BTCUSDT'
    if (u.pathname.endsWith('/klines')) return r.fulfill({ json: candles(sym, u.searchParams.get('interval') ?? '5m', Number(u.searchParams.get('limit') ?? 200), params) })
    if (u.pathname.endsWith('/ticker/price')) return r.fulfill({ json: { price: String(candles(sym, '5m', 200, params).at(-1)![4]) } })
    return r.fulfill({ status: 404, body: '' })
  })
  await page.route('https://api.bybit.com/**', (r) => r.fulfill({ status: 500, body: '' }))
  await page.routeWebSocket(/stream\.binance\.com/, (ws) => ws.close())
}

/** The main app's crypto regime as Crypto Pro reads it. */
export async function fakeRegime(page: Page, zone: 'Risk-off' | 'Risk-on' | null) {
  const today = new Date().toISOString().slice(0, 10)
  await page.route('**/api/regime', (r) => r.fulfill({ json: { stocks: null,
    crypto: zone && { zone, entries: zone === 'Risk-off' ? 'no' : 'yes', score: zone === 'Risk-off' ? 20 : 80, as_of: today } } }))
}

export async function newBot(request: APIRequestContext, name: string, preset = 'default', settings?: Record<string, unknown>) {
  const bot = await (await request.post('/api/pro/bots', { data: { name, preset } })).json()
  if (settings) await request.put(`/api/pro/bots/${bot.id}/state/settings`, { data: { _v: 2, ...settings } })
  return bot.id as string
}

export const state = async (request: APIRequestContext, bot: string) => (await request.get(`/api/pro/bots/${bot}/state`)).json()
