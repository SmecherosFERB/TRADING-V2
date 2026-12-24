// Replays one coin through the code of the Crypto Pro page itself, a minute at a time (see crypto_pro_lab.py).
// node crypto_pro_replay.mjs MINUTES.f64 5m costs|free  →  [[opened, closed, side, reason, pnl, notional], …]
import { readFileSync } from 'node:fs'

const [file, tf, costs] = process.argv.slice(2)
const html = readFileSync(new URL('../../frontend/public/crypto-pro/index.html', import.meta.url), 'utf8')
const from = html.indexOf('const CONFIG = {'), to = html.indexOf('(async function init(){')
if (from < 0 || to < 0) throw new Error('the page has changed: its code was not found')
const buf = readFileSync(file), raw = new Float64Array(buf.buffer, buf.byteOffset, buf.byteLength / 8)

// the page's document, which here swallows everything
const nothing = new Proxy(function () {}, {
  get: (_, k) => (k === Symbol.iterator ? function* () {} : k === Symbol.toPrimitive ? () => '' : nothing), set: () => true, apply: () => nothing,
})
const driver = `
  notify = scheduleRender = syncWebSocket = persistSim = saveSim = saveSignals = () => {}
  settings = { ...DEFAULT_SETTINGS, ...(free ? { takerFeePct: 0, makerFeePct: 0, slippagePct: 0 } : {}) }
  const SYM = 'TESTUSDT', MIN = 60000, len = { '1m': 1, '3m': 3, '5m': 5, '15m': 15, '1h': 60 }
  const frame = (m) => ({ ms: m * MIN, bars: [] })
  const cur = frame(len[tf]), high = frame(len[CONFIG.htfMap[tf]])
  const feed = (f, t, o, h, l, c, v) => {                       // the last candle is the one still forming, as on the exchange
    const start = t - (t % f.ms), b = f.bars[f.bars.length - 1]
    if (b && b.t === start) { if (h > b.h) b.h = h; if (l < b.l) b.l = l; b.c = c; b.v += v; return }
    f.bars.push({ t: start, o, h, l, c, v }); if (f.bars.length > CONFIG.candleLimit) f.bars.shift()
  }
  const out = []
  for (let i = 0; i < raw.length; i += 6) {
    const t = raw[i], o = raw[i + 1], h = raw[i + 2], l = raw[i + 3], c = raw[i + 4], now = t + MIN
    clock.now = now
    feed(cur, t, o, h, l, c, raw[i + 5]); feed(high, t, o, h, l, c, raw[i + 5])
    if (simState.position) {
      const d = simState.position.direction
      managePosition({ adverse: d === 1 ? l : h, favorable: d === 1 ? h : l, last: c, open: o, ts: now })
    }
    setPrice(SYM, c)
    for (const s of signalHistory) if (s.status === 'OPEN') {   // as evaluateOpenSignals, on the minute's range
      const hit = signalHit(s, l, h)
      if (hit) { s.status = hit.reason === 'TP1' ? 'WIN' : 'LOSS'; s.exitPrice = hit.price; s.exitTime = now }
      else if (now - s.entryTime >= settings.signalWindowMin * MIN) { s.status = 'NEUTRAL'; s.exitPrice = c; s.exitTime = now }
    }
    if (signalHistory.length > CONFIG.signalMaxStore) signalHistory = signalHistory.slice(-CONFIG.signalMaxStore)
    if (cur.bars.length < CONFIG.candleLimit || high.bars.length < 60) continue
    const res = analyze(cur.bars, high.bars)
    const sig = createSignal(res, SYM, tf, cur.bars)
    if (sig) handleNewSignal(sig, cur.bars); else tryReentry(res, SYM, tf, cur.bars)
    // the balance goes back to $1,000 once nothing is open
    if (!simState.position) simState.balance = settings.startBalance
    const done = simState.history
    for (; seen < done.length; seen++) if (!done[seen].partial) {
      const x = done[seen]
      out.push([x.entryTime, x.exitTime, x.direction, x.reason, +x.tradePnl.toFixed(4), +(x.initialMargin * x.leverage).toFixed(2)])
    }
    if (done.length > 300) { done.splice(0, done.length - 50); seen = done.length }
  }
  return out`
const clock = { now: 0 }
class Clock extends Date { constructor(...a) { super(...(a.length ? a : [clock.now])) } static now() { return clock.now } }
const page = html.slice(from, to).replace(/^function (notify|scheduleRender|syncWebSocket|persistSim|saveSim|saveSignals)\(/gm, 'let $1 = function (')
const run = new Function('document', 'window', 'localStorage', 'location', 'PRO_BRIDGE', 'Date', 'setTimeout', 'setInterval', 'addEventListener', 'confirm',
  'raw', 'tf', 'free', 'clock', `let seen = 0\n${page}\n${driver}`)
const quiet = () => {}
process.stdout.write(JSON.stringify(run(nothing, nothing, { getItem: () => null, setItem: quiet, removeItem: quiet }, { protocol: 'test:' },
  { ns: (k) => k, bot: 'test', mode: 'test' }, Clock, quiet, quiet, quiet, () => false, raw, tf, costs === 'free', clock)))
