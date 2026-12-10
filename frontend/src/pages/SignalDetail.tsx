import { useMemo } from 'react'
import { Link, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Download, Newspaper } from 'lucide-react'
import { ApiError, getBars, getSignal, signalExportUrl } from '../lib/api'
import { MARKET_LABEL, SETUP_LABEL } from '../lib/labels'
import { fmtDate, fmtPrice, fmtQty, todayLocal } from '../lib/format'
import { PriceChart, type Level } from '../components/PriceChart'
import { OddsCard } from '../components/OddsCard'
import { NewsCard } from '../components/NewsCard'
import { WarningsCard } from '../components/WarningsCard'
import { InsidersCard } from '../components/InsidersCard'
import { EventsCard } from '../components/EventsCard'
import { ChecklistCard, OutcomeCard, PlanCard, ScoreCard } from '../components/SignalCards'
import { ActionBadge, actionOf, isOrder, orderLine } from '../components/ActionBadge'
import { BuyForm } from '../components/BuyForm'
import { Card, EmptyState, Skeleton, buttonClass } from '../components/ui'

export default function SignalDetail() {
  const { id = '' } = useParams()
  const sig = useQuery({ queryKey: ['signal', id], queryFn: () => getSignal(id), retry: false })
  const bars = useQuery({ queryKey: ['bars', id, 250], queryFn: () => getBars(id, 250), enabled: sig.isSuccess })
  const s = sig.data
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
  if (!s) return <div className="space-y-4"><Skeleton className="h-10 w-64" /><Skeleton className="h-[420px]" /></div>

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <Link to="/" className={buttonClass('ghost', 'sm', 'w-9 px-0 text-zinc-400')} aria-label="Back" title="Back"><ArrowLeft className="size-5" /></Link>
        <h1 className="text-2xl font-semibold text-zinc-50">{s.symbol}{s.name && <span className="ml-2 align-middle text-sm font-normal text-zinc-400">({s.name})</span>}</h1>
        <ActionBadge action={actionOf(s)} className="text-sm" />
        <span className="text-sm text-zinc-400">{SETUP_LABEL[s.setup] ?? s.setup} · {MARKET_LABEL[s.market]} · {fmtDate(s.signal_date)}</span>
        <Link to={`/news?symbol=${encodeURIComponent(s.symbol)}&market=${s.market}&hours=72`} className={buttonClass('secondary', 'sm', 'ml-auto')}>
          <Newspaper className="size-4" />Check news
        </Link>
        <a href={signalExportUrl(s.id)} download
          title="Download everything about this signal as Markdown, to attach in a Claude chat"
          className={buttonClass('secondary', 'sm')}>
          <Download className="size-4" />Download .md
        </a>
      </div>
      <Card className="p-2">
        {bars.data ? <PriceChart bars={bars.data} levels={levels} markerDate={s.signal_date} /> : <Skeleton className="h-[420px]" />}
      </Card>
      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <Card className="flex flex-wrap items-center gap-3 p-4">
            <div className="min-w-0 flex-1">
              <div className="text-xs font-medium text-zinc-400">What to do</div>
              <div className="mt-1 text-sm text-zinc-100">
                {isOrder(actionOf(s)) ? orderLine(s) : (s.action_now?.reasons[0] ?? s.reasons[0] ?? '—')}
              </div>
              {s.direction === 'short' && (
                <div className="mt-1 text-xs text-violet-300">Short signal — start on paper: borrow costs and squeeze risk.</div>
              )}
              {s.action_now && s.action_now.reasons.length > 0 && isOrder(actionOf(s)) && (
                <div className="mt-1 text-xs text-zinc-400">{s.action_now.reasons.join(' · ')}</div>
              )}
            </div>
            {s.position ? (
              <Link to="/positions" className={buttonClass('secondary', 'sm')}>
                {s.position.status === 'closed'
                  ? <>Position closed: sold {fmtQty(s.position.qty, s.market)} at {fmtPrice(s.position.exit_price)} — view</>
                  : <>Position open: {fmtQty(s.position.qty, s.market)} @ {fmtPrice(s.position.entry)} — view</>}
              </Link>
            ) : <BuyForm signal={s} today={todayLocal()} />}
          </Card>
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
