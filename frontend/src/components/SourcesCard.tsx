import clsx from 'clsx'
import type { RunsInfo } from '../lib/types'
import { fmtDateTime } from '../lib/format'
import { MARKET_LABEL } from '../lib/labels'
import { Badge, Card, CardHeader, EmptyState } from './ui'

const SOURCE_LABEL: Record<string, string> = {
  yahoo: 'Yahoo Finance', stooq: 'Stooq', binance: 'Binance', binance_mirror: 'Binance (mirror)',
  tradingview: 'TradingView scanner', static: 'Static stock list', coingecko: 'CoinGecko',
  coingecko_global: 'CoinGecko (dominance)', breadth_csv: 'Breadth (public CSV)', uptrend_csv: 'Uptrend ratio (public CSV)',
  yahoo_live: 'Yahoo live prices', binance_live: 'Binance live prices', yahoo_intraday: 'Yahoo half-hour bars',
  yahoo_news: 'Yahoo news', google_news: 'Google News', google_news_dilution: 'Google News (share offerings)',
  google_news_dated: 'Google News (past dates)', stocktwits: 'StockTwits', nasdaq_filings: 'SEC filings (Nasdaq)',
  nasdaq_insiders: 'Insider trades (Nasdaq)', nasdaq_short_interest: 'Short interest (Nasdaq)',
  nasdaq_earnings: 'Earnings dates (Nasdaq)', tradingview_earnings: 'Earnings dates (TradingView)',
  tradingview_profile: 'Company profile (TradingView)', company_figures: 'Company figures (TradingView)', news_yahoo: 'Yahoo Finance news', news_google: 'Google News search',
  news_nasdaq: 'Nasdaq news', news_benzinga: 'Benzinga', news_cointelegraph: 'Cointelegraph', news_coindesk: 'CoinDesk', news_finviz: 'Finviz news', news_hn: 'Hacker News',
  news_reddit: 'Reddit', news_stocktwits: 'StockTwits feed',
  cboe: 'CBOE (VIX)', fred: 'FRED (VIX fallback)', yahoo_vix: 'Yahoo (VIX fallback)', binance_funding: 'Binance funding', okx_funding: 'OKX funding',
}

export function SourcesCard({ info }: { info: RunsInfo | undefined }) {
  return (
    <Card>
      <CardHeader title="Data sources" sub="Status from the latest run (fallback sources take over automatically)." />
      {!info?.sources.length ? (
        <EmptyState title="No source queried yet" />
      ) : (
        <ul className="divide-y divide-zinc-800/70 text-sm">
          {info.sources.map((s) => (
            <li key={s.name} className="flex flex-wrap items-center gap-x-3 gap-y-0.5 px-4 py-2">
              <span className={clsx('size-2 shrink-0 rounded-full', s.ok ? 'bg-emerald-500' : 'bg-rose-500')} />
              <span className="min-w-48 text-zinc-200">{SOURCE_LABEL[s.name] ?? s.name.replace(/^ccxt_/, '').replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase())}</span>
              <span className="text-xs text-zinc-500">last success: {fmtDateTime(s.last_success)}</span>
              {!s.ok && s.last_error && <span className="w-full truncate pl-5 sm:ml-auto sm:w-auto sm:max-w-sm sm:pl-0 text-xs text-rose-300" title={s.last_error}>{s.last_error}</span>}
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
      <CardHeader title="Recent runs" />
      {!info?.runs.length ? (
        <EmptyState title="No runs yet" />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-zinc-800 text-left text-xs text-zinc-500">
              <th className="px-4 py-2 font-medium">Market</th><th className="px-2 font-medium">Started</th>
              <th className="px-2 font-medium">Duration</th><th className="px-2 font-medium">Status</th>
              <th className="px-4 font-medium">Failed symbols</th></tr></thead>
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
                        {r.status === 'ok' ? 'Succeeded' : r.status === 'failed' ? 'Failed' : 'Running'}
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
