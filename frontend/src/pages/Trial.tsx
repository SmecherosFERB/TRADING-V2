import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { Link } from 'react-router'
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge, Card, CardHeader, EmptyState, Skeleton } from '../components/ui'
import { getTrial } from '../lib/api'
import { fmtDate } from '../lib/format'
import type { Trial as TrialData, TrialMember } from '../lib/types'

const pct = (x: number, d = 2) => {
  const v = Math.abs(x * 100).toFixed(d)
  return `${Number(v) === 0 ? '' : x > 0 ? '+' : '−'}${v}%`
}
const usd = (x: number) => x.toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: x < 1000 ? 2 : 0 })
const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
const when = (iso: string) => (new Date(iso).toDateString() === new Date().toDateString() ? time(iso) : `${fmtDate(iso)}, ${time(iso)}`)
const tone = (x: number) => (Math.abs(x) < 0.00005 ? 'text-zinc-300' : x > 0 ? 'text-emerald-300' : 'text-rose-300')
const num = (v: number | string | undefined) => (typeof v === 'number' ? v : null)

/** A value on a line with the zone where the strategy does nothing. */
function Scale({ value, low, high, from, to, left, right, label }: {
  value: number; low: number; high: number; from: number; to: number; left: string; right: string; label: string
}) {
  const at = (x: number) => Math.min(100, Math.max(0, ((x - from) / (to - from)) * 100))
  const inside = value >= low && value <= high
  return (
    <div role="img" aria-label={label}>
      <div className="relative h-7">
        <div className="absolute inset-x-0 top-3 h-1 rounded-full bg-zinc-800" />
        <div className="absolute top-3 h-1 bg-zinc-600" style={{ left: `${at(low)}%`, width: `${at(high) - at(low)}%` }} />
        <div className={clsx('absolute top-1 h-5 w-1 -translate-x-1/2 rounded-full', inside ? 'bg-zinc-200' : value > high ? 'bg-emerald-400' : 'bg-rose-400')}
          style={{ left: `${at(value)}%` }} />
      </div>
      <div className="num flex justify-between text-xs text-zinc-500"><span>{left}</span><span>{right}</span></div>
    </div>
  )
}

/** What the member saw at its last decision, drawn in its own terms. */
function Reading({ m }: { m: TrialMember }) {
  const l = m.last
  if (!l) return <p className="text-sm text-zinc-500">Waiting for its first decision.</p>
  if (m.id === 'intraday') {
    const [price, lower, upper] = [num(l.price), num(l.lower), num(l.upper)]
    if (price == null || lower == null || upper == null) return null
    const pad = (upper - lower) * 0.35
    const text = price > upper ? 'QQQ is above its usual range' : price < lower ? 'QQQ is below its usual range' : 'QQQ is inside its usual range: nothing to do'
    return <><p className="mb-1 text-sm text-zinc-300">{text}</p>
      <Scale value={price} low={lower} high={upper} from={lower - pad} to={upper + pad} left={`sells below ${lower.toFixed(2)}`} right={`buys above ${upper.toFixed(2)}`}
        label={`QQQ at ${price.toFixed(2)}, usual range ${lower.toFixed(2)} to ${upper.toFixed(2)}`} /></>
  }
  if (m.id === 'flows') {
    const p = num(l.position) ?? 0
    return <><p className="mb-1 text-sm text-zinc-300">{Math.abs(p) < 0.05 ? 'Funds are close to balance' : p < 0 ? 'Funds have too many stocks and must sell some' : 'Funds have too few stocks and must buy some'}</p>
      <Scale value={p} low={-0.05} high={0.05} from={-1} to={1} left="stocks short" right="stocks long" label={`Position ${Math.round(p * 100)}% in SPY, the opposite in IEF`} /></>
  }
  if (m.id === 'calm') {
    const [vix, far] = [num(l.vix), num(l.vix3m)]
    if (vix == null || far == null) return null
    return <><p className="mb-1 text-sm text-zinc-300">{vix < far ? 'Calm: fear now is below fear for the next 3 months' : 'Stress: out of the market'}</p>
      <Scale value={far - vix} low={0} high={0} from={-8} to={8} left={`VIX ${vix.toFixed(1)}`} right={`3-month VIX ${far.toFixed(1)}`} label={`VIX ${vix}, 3-month VIX ${far}`} /></>
  }
  return (
    <div className="space-y-2">
      {(['BTC', 'ETH'] as const).map((c) => {
        const up = Math.round((num(l[`${c}_strength`]) ?? 0) * 9)
        return (
          <div key={c} className="flex items-center gap-3 text-sm" aria-label={`${c}: ${up} of 9 trends up`}>
            <span className="w-9 text-zinc-300">{c}</span>
            <span className="flex flex-1 gap-1" aria-hidden>{Array.from({ length: 9 }, (_, i) => <span key={i} className={clsx('h-2 flex-1 rounded-sm', i < up ? 'bg-emerald-400' : 'bg-zinc-800')} />)}</span>
            <span className="num w-24 text-right text-xs text-zinc-500">{up} of 9 up</span>
          </div>
        )
      })}
    </div>
  )
}

function holdings(m: TrialMember) {
  const side = (short: boolean) => m.holdings.filter((h) => h.share < 0 === short).map((h) => `${h.symbol} ${Math.round(Math.abs(h.share) * 100)}%`).join(', ')
  const [long, short] = [side(false), side(true)]
  return [long && `Holds ${long}`, short && `Short ${short}`].filter(Boolean).join('; ') || 'In cash'
}

/** What Alpaca's paper fills cost next to the price the trial decided on. */
function Fills({ a }: { a: TrialData['alpaca'] }) {
  if (a.error) return <p className="px-4 pb-3 text-xs text-amber-300">Alpaca refused the last order: {a.error}</p>
  if (!a.on && !a.trades) return (
    <p className="px-4 pb-3 text-xs text-zinc-500">This one lives or dies by the price really paid. To measure it, send its trades to your Alpaca paper account:{' '}
      <Link className="text-accent hover:underline" to="/admin?tab=alpaca">Admin, Connections</Link>.</p>
  )
  return <p className="px-4 pb-3 text-xs text-zinc-400">{a.slippage == null ? 'Sent to Alpaca paper; no fills yet.'
    : `Alpaca paper: ${a.trades} fills, on average ${Math.abs(a.slippage * 100).toFixed(3)}% ${a.slippage > 0 ? 'worse' : 'better'} than the price decided on. The backtest assumed 0.005% worse.`}</p>
}

function Member({ m, days, alpaca }: { m: TrialMember; days: number; alpaca?: TrialData['alpaca'] }) {
  return (
    <Card className="flex flex-col">
      <div className="px-4 pt-4">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3">
          <h3 className="font-semibold text-zinc-100">{m.name}</h3>
          <div className="num text-xs text-zinc-500">
            {days > 0 && <>{pct(m.today)} since the last close{' '}</>}
            <span className={clsx('ml-2 text-lg font-semibold', tone(m.return))}>{pct(m.return)}</span>
          </div>
        </div>
        <p className="mt-1 max-w-prose text-sm text-zinc-400">{m.what}</p>
      </div>
      <div className="flex-1 px-4 py-4"><Reading m={m} /></div>
      {alpaca && <Fills a={alpaca} />}
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-t border-zinc-800 px-4 py-3 text-xs text-zinc-500">
        <span className="text-zinc-300">
          {holdings(m)}
        </span>
        <span>{m.last ? `Decided ${when(m.last.at)}` : ''}</span>
        <span className="num">{Math.round(m.share * 100)}% of the trial</span>
      </div>
    </Card>
  )
}

function Curve({ t }: { t: TrialData }) {
  const data = t.curve.dates.map((d, i) => ({ date: d, trial: (t.curve.trial[i] - 1) * 100, spy: t.curve.spy ? (t.curve.spy[i] - 1) * 100 : null }))
  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={data} margin={{ top: 10, right: 16, bottom: 0, left: 0 }}>
        <XAxis dataKey="date" tickFormatter={(d) => fmtDate(d)} stroke="var(--color-zinc-500)" fontSize={11} minTickGap={40} />
        <YAxis tickFormatter={(v) => `${v}%`} stroke="var(--color-zinc-500)" fontSize={11} width={44} />
        <Tooltip contentStyle={{ background: 'var(--color-zinc-900)', border: '1px solid var(--color-zinc-700)', color: 'var(--color-zinc-200)', borderRadius: 8 }}
          labelFormatter={(d) => fmtDate(String(d))} formatter={(v, n) => [pct(Number(v) / 100), n]} />
        <Line name="Trial" dataKey="trial" stroke="var(--color-accent)" strokeWidth={2} dot={false} isAnimationActive={false} />
        <Line name="SPY" dataKey="spy" stroke="var(--color-zinc-500)" strokeWidth={1.5} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  )
}

function Fact({ label, children, sub }: { label: string; children: React.ReactNode; sub: string }) {
  return (
    <div>
      <div className="text-sm text-zinc-400">{label}</div>
      <div className="num mt-0.5 text-2xl font-semibold text-zinc-100">{children}</div>
      <div className="mt-0.5 text-xs text-zinc-500">{sub}</div>
    </div>
  )
}

export default function Trial() {
  const q = useQuery({ queryKey: ['trial'], queryFn: getTrial, refetchInterval: 60_000 })
  if (q.isError) return (
    <EmptyState title="The trial couldn't be loaded"><button className="text-sm text-accent hover:underline" onClick={() => q.refetch()}>Try again</button></EmptyState>
  )
  if (!q.data) return <Skeleton className="h-96" />
  const t = q.data, b = t.backtest
  const now = !t.enabled ? 'Switched off in Admin, Advanced settings'
    : t.clock.next ? `Next decision at ${time(t.clock.next)}` : t.clock.open ? 'Closing the day' : 'New York is closed; the coins are still checked every night'
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="max-w-2xl">
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-50">Live trial</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Four strategies trade here in real time, at live prices, on paper. Together they did well in the past, but they failed one of our six checks,
            so there is no money on them and none of these trades is advice to you.
          </p>
        </div>
        <div className="flex items-center gap-2 text-sm text-zinc-300">
          <span className={clsx('size-2 rounded-full', t.enabled && t.clock.open ? 'animate-pulse-dot bg-emerald-500 text-emerald-500' : 'bg-zinc-600')} />{now}
        </div>
      </div>

      <Card className="px-4 py-4">
        <div className="grid grid-cols-2 gap-5 lg:grid-cols-4">
          <Fact label="Result so far" sub={t.started_on ? `${t.days} trading ${t.days === 1 ? 'day' : 'days'} since ${fmtDate(t.started_on)}` : 'Not started yet'}>
            <span className={t.stats ? tone(t.stats.return) : undefined}>{t.stats ? pct(t.stats.return) : '—'}</span></Fact>
          <Fact label="Worst drop so far" sub={`In the past: ${pct(b.max_drawdown, 1)}`}>{t.stats ? pct(t.stats.max_drawdown) : '—'}</Fact>
          <Fact label="Return for its risk" sub={t.stats?.sharpe == null ? `Needs 60 days. In the past: ${b.recent.toFixed(2)}` : `Sharpe above T-bills. In the past: ${b.recent.toFixed(2)}`}>
            {t.stats?.sharpe == null ? '—' : t.stats.sharpe.toFixed(2)}</Fact>
          <Fact label="Verdict on" sub="Needs at least 0.5, better than the Core book, and no drop of 15%">
            <span className="text-lg">{t.judged_on ? fmtDate(t.judged_on) : 'A year after the start'}</span></Fact>
        </div>
        {t.days > 1 && <div className="mt-4"><Curve t={t} /></div>}
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">{t.members.map((m) => <Member key={m.id} m={m} days={t.days} alpaca={m.id === 'intraday' ? t.alpaca : undefined} />)}</div>

      <Card>
        <CardHeader title="Trades" sub={`Every trade the trial made, at the live price of that moment, on a $10,000 paper account for each strategy.${t.decisions.missed ? ` ${t.decisions.missed} of ${t.decisions.done + t.decisions.missed} decisions were missed because the app was off or had no fresh price; they are never filled in afterwards.` : ''}`} />
        {t.trades.length === 0 ? <EmptyState title="No trades yet">They appear here within a minute of being made.</EmptyState> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-zinc-500"><tr>
                <th className="px-2 py-2 first:pl-4 last:pr-4 sm:px-4 font-medium">Time</th><th className="px-2 py-2 first:pl-4 last:pr-4 sm:px-4 font-medium">Trade</th>
                <th className="px-2 py-2 first:pl-4 last:pr-4 sm:px-4 text-right font-medium">Price</th><th className="px-2 py-2 pr-4 text-right font-medium sm:px-4">Amount</th><th className="hidden px-4 py-2 font-medium sm:table-cell">Why</th></tr></thead>
              <tbody className="divide-y divide-zinc-800/70">
                {t.trades.map((x) => (
                  <tr key={x.id}>
                    <td className="num whitespace-nowrap px-2 py-2 first:pl-4 last:pr-4 sm:px-4 text-zinc-400">{when(x.at)}</td>
                    <td className="px-2 py-2 first:pl-4 last:pr-4 sm:px-4 sm:whitespace-nowrap"><Badge tone={x.units > 0 ? 'green' : 'red'}>{x.units > 0 ? 'Buy' : 'Sell'}</Badge> <span className="font-medium text-zinc-100">{x.symbol}</span>
                      <span className="mt-0.5 block text-xs text-zinc-500 sm:hidden" aria-hidden>{x.reason}</span></td>
                    <td className="num px-2 py-2 first:pl-4 last:pr-4 sm:px-4 text-right text-zinc-300">{usd(x.price)}</td>
                    <td className="num px-2 py-2 pr-4 text-right text-zinc-300 sm:px-4">{usd(Math.abs(x.amount))}</td>
                    <td className="hidden min-w-56 px-4 py-2 text-zinc-400 sm:table-cell">{x.member}: {x.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <p className="max-w-prose text-xs text-zinc-500">
        In our backtest ({b.from.slice(0, 4)} to {b.to.slice(0, 4)}) the four together made {pct(b.a_year, 1)} a year with a worst drop of {pct(b.max_drawdown, 1)}. We picked them after seeing those years,
        so expect less. In {b.unseen.days} days of 2026 that no test had touched, they made {pct(b.unseen.return, 1)} (SPY {pct(b.unseen.spy_return, 1)});
        the Nasdaq strategy alone made {pct(b.unseen.intraday_return, 1)}.
        Since the end of 2023 most of the profit came from it: fund rebalancing and calm markets earned about what T-bills pay.
      </p>
    </div>
  )
}
