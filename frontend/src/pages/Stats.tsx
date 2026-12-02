import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getStats } from '../lib/api'
import type { Agg } from '../lib/types'
import { fmtPct, fmtR } from '../lib/format'
import { MARKET_LABEL, SETUP_LABEL, STATUS_LABEL } from '../lib/labels'
import { EquityChart } from '../components/EquityChart'
import { Card, CardHeader, EmptyState, Segmented, Skeleton, Stat } from '../components/ui'

function Breakdown({ title, rows, label }: { title: string; rows: Record<string, Agg>; label: (k: string) => string }) {
  const entries = Object.entries(rows)
  return (
    <Card>
      <CardHeader title={title} />
      {!entries.length ? <EmptyState title="Fără date" /> : (
        <table className="w-full text-sm">
          <thead><tr className="border-b border-zinc-800 text-left text-xs text-zinc-500">
            <th className="px-4 py-2 font-medium" /><th className="px-2 text-right font-medium">Trade-uri</th>
            <th className="px-2 text-right font-medium">Câștig %</th><th className="px-4 text-right font-medium">Expectanță</th></tr></thead>
          <tbody>
            {entries.map(([k, a]) => (
              <tr key={k} className="border-b border-zinc-800/60">
                <td className="px-4 py-2 text-zinc-200">{label(k)}</td>
                <td className="num px-2 text-right text-zinc-400">{a.n}</td>
                <td className="num px-2 text-right text-zinc-300">{fmtPct(a.win_rate)}</td>
                <td className={`num px-4 text-right ${(a.expectancy ?? 0) > 0 ? 'text-emerald-400' : 'text-rose-400'}`}>{fmtR(a.expectancy)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  )
}

export default function Stats() {
  const [market, setMarket] = useState<'' | 'stocks' | 'crypto'>('')
  const [setup, setSetup] = useState('')
  const q = useQuery({ queryKey: ['stats', market, setup], queryFn: () => getStats({ market, setup }) })
  const s = q.data
  const cum = s?.equity.length ? s.equity[s.equity.length - 1].cum_r : 0
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-zinc-50">Acuratețea reală a semnalelor</h1>
          <p className="text-sm text-zinc-500">Calculată doar din semnale urmărite automat până la țintă, stop sau expirare.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Segmented value={market} onChange={setMarket}
            options={[{ value: '', label: 'Toate' }, { value: 'stocks', label: 'Acțiuni' }, { value: 'crypto', label: 'Crypto' }]} />
          <select value={setup} onChange={(e) => setSetup(e.target.value)} aria-label="Setup"
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-300">
            <option value="">Toate setup-urile</option>
            {Object.entries(SETUP_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
      </div>
      {q.isLoading || !s ? <Skeleton className="h-64" /> : (
        <>
          <Card className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3 lg:grid-cols-6">
            <Stat label="Semnale închise" value={s.overall.n} />
            <Stat label="Rată de câștig" value={fmtPct(s.overall.win_rate)} />
            <Stat label="Expectanță" value={fmtR(s.overall.expectancy)} tone={(s.overall.expectancy ?? 0) > 0 ? 'green' : s.overall.expectancy == null ? undefined : 'red'} />
            <Stat label="R cumulat" value={fmtR(cum)} tone={cum > 0 ? 'green' : cum < 0 ? 'red' : undefined} />
            <Stat label="Neactivate" value={s.overall.not_triggered} />
            <Stat label="În desfășurare" value={s.overall.open} />
          </Card>
          {s.overall.n === 0 ? (
            <Card><EmptyState title="Statisticile apar pe măsură ce semnalele se închid">
              Fiecare semnal Confirmat sau Urmărit este urmărit zilnic până atinge ținta, stopul sau expiră după 20 de zile.
            </EmptyState></Card>
          ) : (
            <>
              <Card><CardHeader title="R cumulat în timp" /><div className="p-2"><EquityChart data={s.equity} /></div></Card>
              <div className="grid gap-5 lg:grid-cols-2">
                <Breakdown title="Pe status (Confirmat vs Urmărit)" rows={s.by_status} label={(k) => STATUS_LABEL[k] ?? k} />
                <Breakdown title="Pe setup" rows={s.by_setup} label={(k) => SETUP_LABEL[k] ?? k} />
                <Breakdown title="Pe piață" rows={s.by_market} label={(k) => MARKET_LABEL[k] ?? k} />
                <Breakdown title="Pe regimul pieței" rows={s.by_zone} label={(k) => k} />
              </div>
            </>
          )}
        </>
      )}
    </div>
  )
}
