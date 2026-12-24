import { useDeferredValue, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { getAccountEquity, getExpect } from '../lib/api'
import type { Expect, ExpectRange } from '../lib/types'
import { Card, CardHeader, Segmented, Skeleton } from './ui'

const usd = (x: number) => `$${Math.round(x).toLocaleString('en-US')}`
const pct = (x: number) => `${Math.round(Math.abs(x) * 100)}%`
const input = 'num mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 outline-none focus:border-accent'
const amount = (s: string, max: number) => { const v = Number(s.replace(/[\s,]/g, '')); return Number.isFinite(v) && v >= 0 && v <= max ? v : null }

/** What the numbers say, the uncomfortable part first. */
function summary({ plan, spy }: Expect): string {
  const gap = spy.middle - plan.middle, bad = plan.bad - spy.bad
  const first = gap > 0 ? `In the middle case SPY ends ${usd(gap)} ahead of this plan.` : `In the middle case this plan ends ${usd(-gap)} ahead of SPY.`
  const second = bad > 0 ? `${gap > 0 ? 'In a bad one' : 'In a bad one too'} the plan ends ${usd(bad)} ahead` : `In a bad one SPY ends ${usd(-bad)} ahead`
  return `${first} ${second}, and its worst drop on the way is about ${pct(plan.drop)} where SPY’s is ${pct(spy.drop)}.${gap > 0 ? ' What you buy with the plan is the calmer ride, not more money.' : ''}`
}

function Range({ name, r, scale, paid, main }: { name: string; r: ExpectRange; scale: number; paid: number; main?: boolean }) {
  const at = (x: number) => `${Math.min(100, (x / scale) * 100)}%`
  return (
    <li>
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className={main ? 'font-semibold text-zinc-100' : 'text-zinc-300'}>{name}</span>
        <span className="num text-zinc-400"><b className="font-semibold text-zinc-100">{usd(r.middle)}</b> in the middle</span>
      </div>
      <div className="relative my-1.5 h-4 rounded bg-zinc-800/50" aria-hidden>
        <div className={clsx('absolute inset-y-0 rounded', main ? 'bg-accent/45' : 'bg-zinc-500/45')} style={{ left: at(r.bad), right: `calc(100% - ${at(r.good)})` }} />
        <div className={clsx('absolute inset-y-0 w-0.5', main ? 'bg-accent-strong' : 'bg-zinc-200')} style={{ left: at(r.middle) }} />
        <div className="absolute -inset-y-1 w-px bg-rose-400" style={{ left: at(paid) }} />
      </div>
      <p className="num text-xs text-zinc-500">
        {usd(r.bad)} if it goes badly, {usd(r.good)} if it goes well. {r.lose < 0.005 ? 'Almost no future ends' : `${pct(r.lose)} of the futures end`} below what you put in.
      </p>
    </li>
  )
}

/** A starting sum and a monthly deposit: where it may end, next to SPY and T-bills. */
export function ExpectCard() {
  const account = useQuery({ queryKey: ['positions', 'equity'], queryFn: getAccountEquity })
  const [typed, setTyped] = useState<string | null>(null)
  const [add, setAdd] = useState('100')
  const [years, setYears] = useState<'5' | '10' | '20' | '30'>('10')
  const mine = account.data ? String(Math.round(account.data.value)) : account.isError ? '1000' : ''
  const text = typed ?? mine
  const start = useDeferredValue(text.trim() ? amount(text, 1e9) : null), monthly = useDeferredValue(add.trim() ? amount(add, 1e7) : 0)
  const ready = start != null && monthly != null && start + monthly > 0
  const q = useQuery({ queryKey: ['expect', start, monthly, years], queryFn: () => getExpect(start!, monthly!, Number(years)), enabled: ready, placeholderData: keepPreviousData, staleTime: 3_600_000 })
  const d = q.data
  const scale = d ? Math.max(d.plan.good, d.spy.good, d.paid) : 1
  return (
    <Card>
      <CardHeader title="What to expect from your money" sub="Where it may end: 4,000 futures made of pieces of the last forty years, with a quarter of the gain taken away." />
      <div className="space-y-4 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <label className="w-32 text-xs text-zinc-400">Start with, in $
            <input className={input} inputMode="decimal" value={text} onChange={(e) => setTyped(e.target.value)} /></label>
          <label className="w-32 text-xs text-zinc-400">Add each month, in $
            <input className={input} inputMode="decimal" value={add} onChange={(e) => setAdd(e.target.value)} /></label>
          <Segmented value={years} onChange={setYears} options={[{ value: '5', label: '5 years' }, { value: '10', label: '10' }, { value: '20', label: '20' }, { value: '30', label: '30' }]} />
        </div>
        {!ready && text !== '' ? <p className="text-sm text-zinc-400">Enter an amount to start with or to add.</p>
          : q.isError ? <p className="text-sm text-rose-300">{(q.error as Error).message}</p>
          : !d ? <Skeleton className="h-48" /> : (
          <>
            <p className="max-w-prose text-sm text-zinc-300">{summary(d)}</p>
            <ul className="max-w-3xl space-y-4">
              <Range name="Core book, without coins" r={d.plan} scale={scale} paid={d.paid} main />
              <Range name="SPY, buy and hold" r={d.spy} scale={scale} paid={d.paid} />
            </ul>
            <p className="num text-sm text-zinc-400">
              <span className="mr-1.5 inline-block h-3 w-px bg-rose-400 align-middle" aria-hidden />You put in {usd(d.paid)}. In T-bills alone, at last year’s {d.bills_pct.toFixed(1)}%, it becomes {usd(d.bills)}.
            </p>
            <p className="max-w-prose text-xs text-zinc-500">
              “Badly” and “well” are the edges one future in ten passes. In one of ten the worst drop is at least {pct(d.plan.drop_bad)} with the plan and {pct(d.spy.drop_bad)} with SPY.
              Prices will rise meanwhile: at 2.5% a year, {usd(1000)} in {d.years} years buys what {usd(1000 / 1.025 ** d.years)} buys today. Before tax. Coins are left out, because nobody knows. The future can also be worse than any of the last forty years.
            </p>
          </>
        )}
      </div>
    </Card>
  )
}
