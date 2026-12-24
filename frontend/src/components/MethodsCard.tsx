import { clsx } from 'clsx'
import { useState } from 'react'
import { METHODS, SPY, TRIED, type Place } from '../lib/methods'
import { Card, CardHeader, Segmented } from './ui'

const LABEL: Record<Place, string> = { used: 'Gets money', trial: 'On trial', out: 'Dropped' }
const TONE: Record<Place, string> = { used: 'text-emerald-300', trial: 'text-amber-300', out: 'text-zinc-400' }
const num = (x: number | null) => (x == null ? '–' : x.toFixed(2).replace('-', '−'))

export function MethodsCard() {
  const [dropped, setDropped] = useState(false)
  const rows = METHODS.filter((m) => (m.place === 'out') === dropped)
  const out = METHODS.filter((m) => m.place === 'out').length
  return (
    <Card>
      <CardHeader title="Which methods work?" sub={`${TRIED} versions tested, with the rules written down before each test. The numbers are the return above T-bills for the risk taken, after costs: SPY made ${SPY.older} to 2023 and ${SPY.recent} since. The more versions one tries, the more look good by luck, so close misses are dropped too.`} />
      <div className="px-4 py-3">
        <Segmented value={dropped ? 'out' : 'kept'} onChange={(v) => setDropped(v === 'out')}
          options={[{ value: 'kept', label: `Kept (${METHODS.length - out})` }, { value: 'out', label: `Dropped (${out})` }]} />
      </div>
      <table aria-label="Methods tested" className="w-full text-sm">
        <thead className="text-xs text-zinc-500"><tr>
          <th className="px-4 py-1.5 text-left font-medium">Method</th><th className="px-2 py-1.5 text-right font-medium">To 2023</th>
          <th className="px-2 py-1.5 text-right font-medium">Since</th><th className="px-4 py-1.5 text-right font-medium">Now</th></tr></thead>
        <tbody className="divide-y divide-zinc-800/60">{rows.map((m) => (
          <tr key={m.name} className="align-top">
            <td className="px-4 py-2"><span className="text-zinc-100">{m.name}</span><span className="block max-w-prose text-xs text-zinc-400">{m.why}</span></td>
            <td className="num px-2 py-2 text-right text-zinc-300">{num(m.older)}</td>
            <td className="num px-2 py-2 text-right text-zinc-300">{num(m.recent)}</td>
            <td className={clsx('px-4 py-2 text-right text-xs font-medium', TONE[m.place])}>{LABEL[m.place]}</td>
          </tr>))}</tbody>
      </table>
    </Card>
  )
}
