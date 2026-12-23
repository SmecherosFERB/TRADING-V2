import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getDataQuality } from '../../lib/api'
import type { Market } from '../../lib/types'
import { MARKET_LABEL } from '../../lib/labels'
import { Badge, Card, CardHeader, EmptyState, Segmented, Skeleton } from '../ui'

const CHECK_LABEL: Record<string, string> = {
  positive_prices: 'Zero / negative price', negative_volume: 'Negative volume',
  high_low_consistency: 'High / low inconsistent', dates_unique_increasing: 'Duplicate dates',
  big_move: 'Suspicious move', stale: 'Stale data', non_finite_price: 'Infinite price',
  invalid_data: 'Missing / non-numeric data',
}

export function DataQualityTab() {
  const [market, setMarket] = useState<Market>('stocks')
  const q = useQuery({ queryKey: ['data-quality', market], queryFn: () => getDataQuality(market) })
  const issues = q.data?.issues ?? []
  const skipped = new Set(issues.filter((i) => i.severity === 'error').map((i) => i.symbol)).size
  const warned = new Set(issues.filter((i) => i.severity !== 'error').map((i) => i.symbol)).size
  const plural = (n: number) => `${n} symbol${n === 1 ? '' : 's'}`
  return (
    <Card>
      <CardHeader title="Data quality"
        sub={q.data?.run_id ? `Last run #${q.data.run_id}: ${plural(skipped)} skipped, ${plural(warned)} with warnings. Broken recent bars skip a symbol for that run; warnings are only listed.` : 'Price bars are checked on every run before signals are computed.'}
        right={<Segmented value={market} onChange={setMarket} options={[{ value: 'stocks', label: MARKET_LABEL.stocks }, { value: 'crypto', label: MARKET_LABEL.crypto }]} />} />
      {q.isPending ? <div className="p-4"><Skeleton className="h-24" /></div> : !issues.length ? (
        <EmptyState title="No data problems">The last run found no broken or suspicious price bars.</EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-left text-sm">
            <thead className="text-xs text-zinc-400"><tr>
              <th className="px-4 py-2 font-medium">Symbol</th><th className="px-4 py-2 font-medium">Problem</th>
              <th className="px-4 py-2 font-medium">Effect</th><th className="px-4 py-2 font-medium">Detail</th>
            </tr></thead>
            <tbody className="divide-y divide-zinc-800/80">
              {issues.map((i, k) => (
                <tr key={k}>
                  <td className="px-4 py-2 font-medium text-zinc-100">{i.symbol}</td>
                  <td className="px-4 py-2 text-zinc-300">{CHECK_LABEL[i.check] ?? i.check}</td>
                  <td className="px-4 py-2">{i.severity === 'error' ? <Badge tone="red">Skipped</Badge> : <Badge tone="amber">Warning</Badge>}</td>
                  <td className="px-4 py-2 text-zinc-400">{i.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}
