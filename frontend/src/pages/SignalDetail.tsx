import { useMemo } from 'react'
import { Link, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Download } from 'lucide-react'
import { ApiError, getBars, getSignal, signalExportUrl } from '../lib/api'
import { MARKET_LABEL, SETUP_LABEL } from '../lib/labels'
import { fmtDate } from '../lib/format'
import { PriceChart, type Level } from '../components/PriceChart'
import { OddsCard } from '../components/OddsCard'
import { NewsCard } from '../components/NewsCard'
import { WarningsCard } from '../components/WarningsCard'
import { InsidersCard } from '../components/InsidersCard'
import { EventsCard } from '../components/EventsCard'
import { ChecklistCard, OutcomeCard, PlanCard, ScoreCard } from '../components/SignalCards'
import { StatusBadge } from '../components/StatusBadge'
import { Card, EmptyState, Skeleton } from '../components/ui'

export default function SignalDetail() {
  const { id = '' } = useParams()
  const sig = useQuery({ queryKey: ['signal', id], queryFn: () => getSignal(id), retry: false })
  const bars = useQuery({ queryKey: ['bars', id, 250], queryFn: () => getBars(id, 250), enabled: sig.isSuccess })
  const s = sig.data
  const levels = useMemo<Level[]>(() => (s ? [
    { price: s.entry, color: '#e4e4e7', title: 'Entry' },
    { price: s.stop, color: '#fb7185', title: 'Stop' },
    { price: s.target_2r, color: '#34d399', title: 'Target 2R' },
    { price: s.target_3r, color: '#34d399', title: '3R', dashed: true },
  ] : []), [s])

  if (sig.error instanceof ApiError && sig.error.status === 404)
    return (
      <Card><EmptyState title="Signal not found"><Link to="/" className="text-emerald-400 hover:underline">Back to today's signals</Link></EmptyState></Card>
    )
  if (!s) return <div className="space-y-4"><Skeleton className="h-10 w-64" /><Skeleton className="h-[420px]" /></div>

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <Link to="/" className="rounded-md p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200" aria-label="Back"><ArrowLeft className="size-5" /></Link>
        <h1 className="text-2xl font-semibold text-zinc-50">{s.symbol}</h1>
        <StatusBadge status={s.status} />
        <span className="text-sm text-zinc-400">{SETUP_LABEL[s.setup] ?? s.setup} · {MARKET_LABEL[s.market]} · {fmtDate(s.signal_date)}</span>
        <a href={signalExportUrl(s.id)} download
          title="Download everything about this signal as Markdown, to attach in a Claude chat"
          className="ml-auto inline-flex items-center gap-2 rounded-lg border border-zinc-700 px-3 py-1.5 text-sm font-medium text-zinc-200 transition hover:bg-zinc-800">
          <Download className="size-4" />Download .md
        </a>
      </div>
      <Card className="p-2">
        {bars.data ? <PriceChart bars={bars.data} levels={levels} markerDate={s.signal_date} /> : <Skeleton className="h-[420px]" />}
      </Card>
      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <WarningsCard warnings={s.insights?.warnings ?? []} />
          <OddsCard symbol={s.odds_symbol} setup={s.odds_setup}
            ranges={{ symbol: s.insights?.winrate_ci_symbol ?? null, setup: s.insights?.winrate_ci_setup ?? null }} />
          <PlanCard s={s} />
          <OutcomeCard s={s} />
        </div>
        <div className="space-y-5">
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
