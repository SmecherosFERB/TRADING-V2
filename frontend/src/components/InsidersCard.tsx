import { useQuery } from '@tanstack/react-query'
import { getInsiders } from '../lib/api'
import { fmtDate, fmtPrice } from '../lib/format'
import { Card, CardHeader, Skeleton } from './ui'

const num = (n: number) => n.toLocaleString('en-US')
const signed = (n: number) => (n > 0 ? `+${num(n)}` : num(n))

export function InsidersCard({ signalId }: { signalId: number }) {
  const q = useQuery({ queryKey: ['insiders', signalId], queryFn: () => getInsiders(signalId), staleTime: 3_600_000 })
  return (
    <Card>
      <CardHeader title="Insider transactions" right={<span className="text-xs text-zinc-500">Nasdaq · now</span>} />
      <div className="p-4 text-sm">
        {q.isPending && <Skeleton className="h-24" />}
        {q.isError && <p className="text-zinc-500">Insider data unavailable right now</p>}
        {q.data && (
          <>
            <table className="mb-3 w-full text-left text-xs">
              <thead className="text-zinc-500">
                <tr><th className="font-normal"><span className="sr-only">Period</span></th><th className="font-normal">Buys</th><th className="font-normal">Sells</th><th className="font-normal">Net shares</th></tr>
              </thead>
              <tbody className="text-zinc-300">
                <tr><td className="text-zinc-500">3 months</td><td>{q.data.summary.buys_3m}</td><td>{q.data.summary.sells_3m}</td>
                  <td className={q.data.summary.net_shares_3m < 0 ? 'text-rose-300' : 'text-emerald-300'}>{signed(q.data.summary.net_shares_3m)}</td></tr>
                <tr><td className="text-zinc-500">12 months</td><td>{q.data.summary.buys_12m}</td><td>{q.data.summary.sells_12m}</td>
                  <td className={q.data.summary.net_shares_12m < 0 ? 'text-rose-300' : 'text-emerald-300'}>{signed(q.data.summary.net_shares_12m)}</td></tr>
              </tbody>
            </table>
            {q.data.trades.length === 0 ? <p className="text-zinc-500">No recent transactions</p> : (
              <ul className="space-y-2">
                {q.data.trades.slice(0, 6).map((t, i) => (
                  <li key={i} className={`flex flex-wrap items-baseline justify-between gap-x-2 border-t border-zinc-800 pt-2 ${t.open_market === false ? 'opacity-55' : ''}`}>
                    <span className="font-medium text-zinc-200">{t.insider}</span>
                    <span className="text-xs text-zinc-500">{fmtDate(t.date)}</span>
                    <span className="w-full text-xs text-zinc-400">{t.relation} · {t.type} · <span>{num(t.shares)}</span>{t.price ? ` @ ${fmtPrice(t.price)}` : ''}
                      {t.open_market === false && <span className="ml-1 text-zinc-500">(not an open-market trade)</span>}
                      {t.planned && <span className="ml-1 text-zinc-500">(planned 10b5-1 trade)</span>}</span>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </Card>
  )
}
