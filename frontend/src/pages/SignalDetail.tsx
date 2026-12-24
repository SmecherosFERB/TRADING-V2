import { useMemo, useSyncExternalStore } from 'react'
import { Link, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Download, Newspaper } from 'lucide-react'
import { ApiError, getBars, getSignal, signalExportUrl } from '../lib/api'
import { MARKET_LABEL, SETUP_LABEL } from '../lib/labels'
import { fmtDate } from '../lib/format'
import { PriceChart, type Level } from '../components/PriceChart'
import { OddsCard } from '../components/OddsCard'
import { NewsCard } from '../components/NewsCard'
import { WarningsCard } from '../components/WarningsCard'
import { InsidersCard } from '../components/InsidersCard'
import { EventsCard } from '../components/EventsCard'
import { ChecklistCard, OutcomeCard, ScoreCard } from '../components/SignalCards'
import { PlanBlock } from '../components/PlanBlock'
import { Card, EmptyState, Skeleton, buttonClass } from '../components/ui'

const WIDE = '(min-width: 1024px)'
function useWide(): boolean {
  return useSyncExternalStore(
    (cb) => { const m = typeof matchMedia === 'function' ? matchMedia(WIDE) : null; m?.addEventListener?.('change', cb); return () => m?.removeEventListener?.('change', cb) },
    () => typeof matchMedia === 'function' && matchMedia(WIDE).matches,
    () => true)
}

export default function SignalDetail() {
  const { id = '' } = useParams()
  const sig = useQuery({ queryKey: ['signal', id], queryFn: () => getSignal(id), retry: false })
  const bars = useQuery({ queryKey: ['bars', id, 250], queryFn: () => getBars(id, 250), enabled: sig.isSuccess })
  const s = sig.data
  const wide = useWide()
  const levels = useMemo<Level[]>(() => (s ? [
    { price: s.entry, color: 'var(--color-zinc-200)', title: 'Entry' },
    { price: s.stop, color: 'var(--color-rose-400)', title: 'Stop' },
    { price: s.target_2r, color: 'var(--color-emerald-400)', title: 'Target 2R' },
    { price: s.target_3r, color: 'var(--color-emerald-400)', title: '3R', dashed: true },
  ] : []), [s])

  if (sig.error instanceof ApiError && sig.error.status === 404)
    return (
      <Card><EmptyState title="Signal not found"><Link to="/" className="text-accent hover:underline">Back to today's signals</Link></EmptyState></Card>
    )
  if (!s) return <div className="space-y-4"><Skeleton className="h-10 w-64" /><Skeleton className="h-[520px]" /></div>

  const chartH = wide ? 560 : 360
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start gap-3">
        <Link to="/" className={buttonClass('ghost', 'sm', 'mt-1 w-9 px-0! text-zinc-400')} aria-label="Back" title="Back"><ArrowLeft className="size-5" /></Link>
        <div className="min-w-0">
          <h1 className="text-3xl font-semibold tracking-tight text-zinc-50">{s.symbol}{s.name && <span className="ml-2 align-middle text-sm font-normal text-zinc-400">({s.name})</span>}</h1>
          <p className="mt-0.5 text-sm text-zinc-400">{SETUP_LABEL[s.setup] ?? s.setup}, {MARKET_LABEL[s.market]}, found {fmtDate(s.signal_date)}</p>
        </div>
        <div className="ml-auto flex flex-wrap gap-2">
          <Link to={`/news?symbol=${encodeURIComponent(s.symbol)}&market=${s.market}&hours=72`} className={buttonClass('secondary', 'sm')}>
            <Newspaper className="size-4" />Check news
          </Link>
          <a href={signalExportUrl(s.id)} download
            title="Download everything about this signal as Markdown, to attach in a Claude chat"
            className={buttonClass('secondary', 'sm')}>
            <Download className="size-4" />Download .md
          </a>
        </div>
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[minmax(0,1fr)_400px]">
        <Card className="p-2 sm:p-3">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-2 pb-2 pt-1 text-xs text-zinc-400">
            <span className="font-medium text-zinc-200">Daily chart, last 250 days</span>
            <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded bg-zinc-200" />Entry</span>
            <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded bg-rose-400" />Stop</span>
            <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded bg-emerald-400" />Targets</span>
            <span className="flex items-center gap-1.5"><span className="size-0 border-x-4 border-b-[6px] border-x-transparent border-b-amber-400" />Signal day</span>
          </div>
          {bars.data ? <PriceChart bars={bars.data} levels={levels} markerDate={s.signal_date} height={chartH} />
            : <Skeleton className="h-[360px] lg:h-[560px]" />}
        </Card>
        <div className="lg:sticky lg:top-20"><PlanBlock s={s} /></div>
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <WarningsCard warnings={s.insights?.warnings ?? []} />
          <OddsCard symbol={s.odds_symbol} setup={s.odds_setup}
            ranges={{ symbol: s.insights?.winrate_ci_symbol ?? null, setup: s.insights?.winrate_ci_setup ?? null }} />
          <OutcomeCard s={s} />
        </div>
        <div className="space-y-6">
          <NewsCard context={s.context} market={s.market} />
          <EventsCard symbol={s.symbol} market={s.market} />
          {s.market === 'stocks' && <InsidersCard signalId={s.id} />}
          <ScoreCard s={s} />
          <ChecklistCard s={s} />
        </div>
      </div>
    </div>
  )
}
