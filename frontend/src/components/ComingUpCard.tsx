import { useQuery } from '@tanstack/react-query'
import { getComing } from '../lib/api'
import type { ComingUp } from '../lib/types'
import { Card, CardHeader } from './ui'

const DOT: Record<ComingUp['kind'], string> = { check: 'bg-accent', closed: 'bg-zinc-600', short: 'bg-zinc-600', event: 'bg-sky-400' }
const at = (d: string) => new Date(`${d}T12:00:00`)

/** When to open the app next: the portfolios' checks, the days without trading, and your own events. */
export function ComingUpCard() {
  const d = useQuery({ queryKey: ['coming'], queryFn: getComing, retry: false }).data
  if (!d?.length) return null
  return (
    <Card>
      <CardHeader title="Coming up" sub="The next two weeks." />
      <ul className="divide-y divide-zinc-800/60">
        {d.map((x, i) => (
          <li key={`${x.on}${x.title}`} className="flex gap-3 px-4 py-2.5 text-sm">
            <span className="w-14 shrink-0 text-xs leading-5 text-zinc-400">{x.on !== d[i - 1]?.on && <>{at(x.on).toLocaleDateString('en-US', { weekday: 'short' })} {at(x.on).getDate()}</>}</span>
            <span aria-hidden className={`mt-1.5 size-2 shrink-0 rounded-full ${DOT[x.kind]}`} />
            <span className="min-w-0"><span className="font-medium text-zinc-100">{x.title}</span><span className="block text-xs text-zinc-400">{x.detail}</span></span>
          </li>
        ))}
      </ul>
    </Card>
  )
}
