import clsx from 'clsx'
import type { RunsInfo } from '../lib/types'
import { fmtDateTime } from '../lib/format'
import { MARKET_LABEL } from '../lib/labels'
import { Badge, Card, CardHeader, EmptyState } from './ui'

const SOURCE_LABEL: Record<string, string> = {
  yahoo: 'Yahoo Finance', stooq: 'Stooq', binance: 'Binance', binance_mirror: 'Binance (oglindă)',
  tradingview: 'TradingView scanner', static: 'Listă statică acțiuni', coingecko: 'CoinGecko',
  coingecko_global: 'CoinGecko (dominanță)', breadth_csv: 'Breadth (CSV public)', uptrend_csv: 'Uptrend ratio (CSV public)',
  fred: 'FRED (VIX)', yahoo_vix: 'Yahoo (VIX, rezervă)', binance_funding: 'Funding Binance', okx_funding: 'Funding OKX',
}

export function SourcesCard({ info }: { info: RunsInfo | undefined }) {
  return (
    <Card>
      <CardHeader title="Surse de date" sub="Starea din ultima rulare (sursele de rezervă preiau automat)." />
      {!info?.sources.length ? (
        <EmptyState title="Nicio sursă interogată încă" />
      ) : (
        <ul className="divide-y divide-zinc-800/70 text-sm">
          {info.sources.map((s) => (
            <li key={s.name} className="flex items-center gap-3 px-4 py-2">
              <span className={clsx('size-2 rounded-full', s.ok ? 'bg-emerald-500' : 'bg-rose-500')} />
              <span className="w-56 text-zinc-200">{SOURCE_LABEL[s.name] ?? s.name}</span>
              <span className="text-xs text-zinc-500">ultimul succes: {fmtDateTime(s.last_success)}</span>
              {!s.ok && s.last_error && <span className="ml-auto max-w-sm truncate text-xs text-rose-300" title={s.last_error}>{s.last_error}</span>}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

export function RunsCard({ info }: { info: RunsInfo | undefined }) {
  return (
    <Card>
      <CardHeader title="Rulări recente" />
      {!info?.runs.length ? (
        <EmptyState title="Nicio rulare încă" />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-zinc-800 text-left text-xs text-zinc-500">
              <th className="px-4 py-2 font-medium">Piață</th><th className="px-2 font-medium">Început</th>
              <th className="px-2 font-medium">Durată</th><th className="px-2 font-medium">Status</th>
              <th className="px-4 font-medium">Simboluri eșuate</th></tr></thead>
            <tbody>
              {info.runs.map((r) => {
                const dur = r.finished_at ? Math.round((Date.parse(r.finished_at) - Date.parse(r.started_at)) / 1000) : null
                const failed = (r.summary?.failed_symbols as string[] | undefined) ?? []
                return (
                  <tr key={r.id} className="border-b border-zinc-800/60">
                    <td className="px-4 py-2 text-zinc-200">{MARKET_LABEL[r.market]}</td>
                    <td className="px-2 text-zinc-400">{fmtDateTime(r.started_at)}</td>
                    <td className="num px-2 text-zinc-400">{dur == null ? '—' : dur < 120 ? `${dur}s` : `${Math.round(dur / 60)} min`}</td>
                    <td className="px-2">
                      <Badge tone={r.status === 'ok' ? 'green' : r.status === 'failed' ? 'red' : 'amber'}>
                        {r.status === 'ok' ? 'Reușită' : r.status === 'failed' ? 'Eșuată' : 'În curs'}
                      </Badge>
                    </td>
                    <td className="px-4 text-xs text-zinc-500" title={failed.join(', ')}>{failed.length}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}
