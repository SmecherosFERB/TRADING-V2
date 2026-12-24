import clsx from 'clsx'
import { CartesianGrid, ErrorBar, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from 'recharts'
import type { CalBucket, PeriodAgg, Validation } from '../lib/types'
import { SETUP_LABEL } from '../lib/labels'
import { Card, CardHeader, EmptyState } from './ui'

const pc = (x: number | null | undefined) => (x == null ? '—' : `${Math.round(x * 100)}%`)
const rr = (x: number | null | undefined) => (x == null ? '—' : `${x > 0 ? '+' : ''}${x.toFixed(2)}R`)

/** Plain-language verdict for one calibration bucket. */
export function verdict(predicted: number, actual: number): string {
  const diff = Math.round((predicted - actual) * 100)
  if (Math.abs(diff) < 5) return 'about right'
  return diff > 0 ? `overestimates by ${diff} points` : `underestimates by ${-diff} points`
}

function Cell({ a }: { a: PeriodAgg | undefined }) {
  if (!a || !a.n) return <span className="text-zinc-500">no cases yet</span>
  return (
    <span className="num">
      <span className="text-zinc-100">{a.n.toLocaleString('en-US')}</span>
      <span className="text-zinc-400"> · {pc(a.win_rate)}{a.win_ci ? ` (${pc(a.win_ci[0])}–${pc(a.win_ci[1])})` : ''} · </span>
      <span className={clsx((a.expectancy ?? 0) > 0 ? 'text-emerald-300' : 'text-rose-300')}>{rr(a.expectancy)}</span>
    </span>
  )
}

export function OutOfSampleCard({ data }: { data: Validation }) {
  const names = Object.keys(data.setups)
  return (
    <Card>
      <CardHeader title="Out-of-sample check"
        sub="Cases · win rate (95% range) · expectancy per setup, across the universe." />
      {!names.length ? (
        <EmptyState title="No history statistics yet">They are computed at the next universe-stats refresh (or Admin → Health → Recompute).</EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead className="text-xs text-zinc-400"><tr>
              <th className="px-4 py-2 font-medium">Setup</th>
              <th className="px-4 py-2 font-medium">Older years</th>
              <th className="px-4 py-2 font-medium">Last {data.recent_years} years</th>
              <th className="px-4 py-2 font-medium">Live tracked</th>
            </tr></thead>
            <tbody className="divide-y divide-zinc-800/80">
              {names.map((n) => {
                const s = data.setups[n]
                return (
                  <tr key={n}>
                    <td className="px-4 py-2.5 font-medium text-zinc-200">{SETUP_LABEL[n] ?? n}</td>
                    <td className="px-4 py-2.5"><Cell a={s.periods?.older} /></td>
                    <td className="px-4 py-2.5"><Cell a={s.periods?.recent} /></td>
                    <td className="px-4 py-2.5"><Cell a={s.live} /></td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="border-t border-zinc-800/80 px-4 py-3 text-xs text-zinc-400">
        The rules were written in 2026, so every backtest year is partly in-sample: the older vs recent split is a
        robustness check. <span className="text-zinc-300">Live tracked signals are the true out-of-sample test.</span>
      </p>
    </Card>
  )
}

function Table({ rows }: { rows: CalBucket[] }) {
  return (
    <table className="w-full text-left text-sm">
      <thead className="text-xs text-zinc-400"><tr>
        <th className="py-1.5 pr-3 font-medium last:pr-0">App said</th><th className="py-1.5 pr-3 font-medium last:pr-0">Cases</th>
        <th className="py-1.5 pr-3 font-medium last:pr-0">Actually won</th><th className="py-1.5 pr-3 font-medium last:pr-0">Verdict</th>
      </tr></thead>
      <tbody className="divide-y divide-zinc-800/80">
        {rows.map((b) => {
          const v = verdict(b.predicted, b.actual)
          return (
            <tr key={b.bucket}>
              <td className="py-1.5 pr-3 text-zinc-300">{b.bucket}% <span className="text-zinc-500">(avg {pc(b.predicted)})</span></td>
              <td className="num py-1.5 pr-3 text-zinc-300">{b.n.toLocaleString('en-US')}</td>
              <td className="num py-1.5 pr-3 text-zinc-100">{pc(b.actual)}{b.ci ? <span className="text-zinc-500"> ({pc(b.ci[0])}–{pc(b.ci[1])})</span> : null}</td>
              <td className={clsx('py-1.5', v === 'about right' ? 'text-emerald-300' : 'text-amber-300')}>{v}</td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

export function CalibrationCard({ backtest, live, setupLabel }: { backtest: CalBucket[]; live: CalBucket[]; setupLabel: string }) {
  const pts = (rows: CalBucket[]) => rows.map((b) => ({
    x: Math.round(b.predicted * 100), y: Math.round(b.actual * 100), n: b.n,
    err: b.ci ? [Math.round((b.actual - b.ci[0]) * 100), Math.round((b.ci[1] - b.actual) * 100)] : [0, 0],
  }))
  return (
    <Card>
      <CardHeader title="Calibration — when the app says X%, does X% win?"
        sub={`${setupLabel}: each past trade is scored with only the trades that had already finished (no look-ahead). Dots on the dashed line = honest numbers.`} />
      {!backtest.length && !live.length ? (
        <EmptyState title="No calibration data yet">It is computed at the next universe-stats refresh.</EmptyState>
      ) : (
        <div className="grid gap-4 p-4 lg:grid-cols-2">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart margin={{ top: 8, right: 12, bottom: 18, left: 0 }}>
                <CartesianGrid stroke="var(--color-zinc-800)" />
                <XAxis type="number" dataKey="x" domain={[0, 100]} unit="%" tick={{ fill: 'var(--color-zinc-400)', fontSize: 11 }}
                  label={{ value: 'App said', position: 'insideBottom', offset: -10, fill: 'var(--color-zinc-400)', fontSize: 11 }} />
                <YAxis type="number" dataKey="y" domain={[0, 100]} unit="%" tick={{ fill: 'var(--color-zinc-400)', fontSize: 11 }} width={44} />
                <ZAxis type="number" dataKey="n" range={[40, 400]} />
                <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 100, y: 100 }]} stroke="var(--color-zinc-600)" strokeDasharray="4 4" />
                <Tooltip cursor={false} contentStyle={{ background: 'var(--color-zinc-900)', border: '1px solid var(--color-zinc-700)', color: 'var(--color-zinc-200)', fontSize: 12 }}
                  formatter={(val, name) => [name === 'n' ? val : `${val}%`, name === 'x' ? 'App said' : name === 'y' ? 'Actually won' : 'Cases']} />
                <Scatter name="History" data={pts(backtest)} fill="#34d399"><ErrorBar dataKey="err" direction="y" stroke="#34d399" /></Scatter>
                {live.length > 0 && <Scatter name="Live (all setups)" data={pts(live)} fill="var(--color-amber-400)"><ErrorBar dataKey="err" direction="y" stroke="var(--color-amber-400)" /></Scatter>}
              </ScatterChart>
            </ResponsiveContainer>
          </div>
          <div className="space-y-4">
            <div><div className="mb-1 text-xs font-medium text-emerald-300">History (walk-forward)</div><Table rows={backtest} /></div>
            <div><div className="mb-1 text-xs font-medium text-amber-300">Live tracked signals (all setups)</div>
              {live.length ? <Table rows={live} /> : <p className="text-xs text-zinc-500">No closed live signals yet.</p>}</div>
          </div>
        </div>
      )}
    </Card>
  )
}
