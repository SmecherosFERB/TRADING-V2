import { useDeferredValue, useState } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { getAccountEquity, getExpect, getPortfolios, putAdminSettings } from '../lib/api'
import type { Expect, ExpectRange } from '../lib/types'
import { useToast } from './Toast'
import { Button, Card, CardHeader, Segmented, Skeleton } from './ui'

const usd = (x: number) => `$${Math.round(x).toLocaleString('en-US')}`
const pct = (x: number) => `${Math.round(Math.abs(x) * 100)}%`
const input = 'num mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 outline-none focus:border-accent'
const amount = (s: string, max: number) => { const v = Number(s.replace(/[\s,]/g, '')); return Number.isFinite(v) && v >= 0 && v <= max ? v : null }

/** What the numbers say, the uncomfortable part first. */
function summary({ plan, spy }: Expect, kept: number, name = 'the plan'): string {
  if (kept === 100) return `All of it in SPY is SPY: the middle case with the most money, and a typical worst drop on the way of ${pct(spy.drop)}.`
  const gap = spy.middle - plan.middle, bad = plan.bad - spy.bad
  const first = gap > 0 ? `In the middle case SPY ends ${usd(gap)} ahead of ${name}.` : `In the middle case ${name} ends ${usd(-gap)} ahead of SPY.`
  const second = bad > 0 ? `${gap > 0 ? 'In a bad one' : 'In a bad one too'} ${name} ends ${usd(bad)} ahead` : `In a bad one SPY ends ${usd(-bad)} ahead`
  return `${first} ${second}, and its worst drop on the way is about ${pct(plan.drop)} where SPY’s is ${pct(spy.drop)}.${gap > 0 ? ` What you buy with ${name} is the calmer ride, not more money.` : ''}`
}

function Range({ name, r, scale, paid, main }: { name: string; r: ExpectRange; scale: number; paid: number; main?: boolean }) {
  const at = (x: number) => `${Math.min(100, (x / scale) * 100)}%`
  return (
    <li>
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className={main ? 'font-semibold text-zinc-100' : 'text-zinc-300'}>{name}</span>
        <span className="num whitespace-nowrap text-zinc-400"><b className="font-semibold text-zinc-100">{usd(r.middle)}</b> in the middle</span>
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
  const [choice, setChoice] = useState<string | null>(null)
  const [years, setYears] = useState<'5' | '10' | '20' | '30'>('10')
  const mine = account.data ? String(Math.round(account.data.value)) : account.isError ? '1000' : ''
  const text = typed ?? mine
  const start = useDeferredValue(text.trim() ? amount(text, 1e9) : null), monthly = useDeferredValue(add.trim() ? amount(add, 1e7) : 0)
  const ready = start != null && monthly != null && start + monthly > 0
  const core = useQuery({ queryKey: ['portfolios'], queryFn: getPortfolios }).data?.core
  const now = core?.market_pct ?? 0, kept = choice == null ? now : Number(choice)
  const q = useQuery({ queryKey: ['expect', start, monthly, years, kept], queryFn: () => getExpect(start!, monthly!, Number(years), kept), enabled: ready, placeholderData: keepPreviousData, staleTime: 3_600_000 })
  const qc = useQueryClient(), toast = useToast()
  const save = useMutation({
    mutationFn: () => putAdminSettings({ 'strategies.core_book.market_pct': kept }),
    onSuccess: () => { toast(`Your plan now keeps ${kept}% in SPY. If this week’s trades are placed, the change comes with the next check.`); void qc.invalidateQueries() },
    onError: (e: Error) => toast(e.message, 'error'),
  })
  const parts = [...new Set([0, 25, 50, 75, 100, now])].sort((a, b) => a - b)
  const d = q.data
  const scale = d ? Math.max(d.plan.good, d.mix?.good ?? 0, d.spy.good, d.paid) : 1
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
        <div>
          <p className="mb-1.5 text-xs text-zinc-400">Part of the plan that always stays in SPY, whatever its rules say</p>
          <div className="flex flex-wrap items-center gap-3">
            <Segmented value={String(kept)} onChange={setChoice} options={parts.map((p) => ({ value: String(p), label: p === 0 ? 'None' : `${p}%` }))} />
            {core?.enabled && !core.simple && kept !== now && <Button variant="secondary" size="sm" disabled={save.isPending} onClick={() => save.mutate()}>Use {kept}% in my plan</Button>}
          </div>
        </div>
        {!ready && text !== '' ? <p className="text-sm text-zinc-400">Enter an amount to start with or to add.</p>
          : q.isError ? <p className="text-sm text-rose-300">{(q.error as Error).message}</p>
          : !d ? <Skeleton className="h-48" /> : (
          <>
            <p className="max-w-prose text-sm text-zinc-300">{core?.simple && d.mix ? summary({ ...d, plan: d.mix }, 0, 'the 60/40') : summary(d, kept)}</p>
            <ul className="max-w-3xl space-y-4">
              <Range name={kept ? `The plan, ${kept}% in SPY` : 'The plan, without coins'} r={d.plan} scale={scale} paid={d.paid} main={!core?.simple} />
              {d.mix && <Range name={core?.simple ? 'The simple 60/40, your choice now' : 'A simple 60/40: US stocks and bonds'} r={d.mix} scale={scale} paid={d.paid} main={core?.simple} />}
              <Range name="SPY, buy and hold" r={d.spy} scale={scale} paid={d.paid} />
            </ul>
            <p className="num text-sm text-zinc-400">
              <span className="mr-1.5 inline-block h-3 w-px bg-rose-400 align-middle" aria-hidden />You put in {usd(d.paid)}. In T-bills alone, at last year’s {d.bills_pct.toFixed(1)}%, it becomes {usd(d.bills)}.
            </p>
            <p className="max-w-prose text-xs text-zinc-500">
              “Badly” and “well” are the edges one future in ten passes. In one of ten the worst drop is at least {pct(d.plan.drop_bad)} with the plan{d.mix && <>, {pct(d.mix.drop_bad)} with the 60/40</>} and {pct(d.spy.drop_bad)} with SPY.
              {d.fee ? ` Your fee of $${d.fee.toFixed(2)} an order is taken off, for as many orders as each one needs.` : ''}
              Prices will rise meanwhile: at 2.5% a year, {usd(1000)} in {d.years} years buys what {usd(1000 / 1.025 ** d.years)} buys today. Before tax. Coins are left out, because nobody knows. The future can also be worse than any of the last forty years.
            </p>
          </>
        )}
      </div>
    </Card>
  )
}
