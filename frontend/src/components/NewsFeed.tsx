import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { motion } from 'motion/react'
import { ExternalLink } from 'lucide-react'
import { getNewsCheck } from '../lib/api'
import type { FeedItem, FeedPlatform, Market } from '../lib/types'
import { Badge, Button, Card, CardHeader, EmptyState, Skeleton, ToggleChip } from './ui'

const WINDOWS = [{ hours: 24, label: '24h' }, { hours: 48, label: '48h' }, { hours: 72, label: '72h' }, { hours: 168, label: '1 week' }]
const PLATFORM: Record<FeedPlatform, { label: string; tone: 'blue' | 'amber' | 'green' | 'neutral' }> = {
  news: { label: 'News', tone: 'blue' }, reddit: { label: 'Reddit', tone: 'amber' },
  stocktwits: { label: 'StockTwits', tone: 'green' }, hn: { label: 'Hacker News', tone: 'neutral' },
}
const VETO = new Set(['dilution', 'investigation', 'hack', 'delisting'])
const PAGE = 60

function minutesSince(iso: string) {
  return Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60000))
}

function ago(iso: string) {
  const m = (Date.now() - Date.parse(iso)) / 60000
  if (m < 60) return `${Math.max(1, Math.round(m))}m ago`
  if (m < 1440) return `${Math.round(m / 60)}h ago`
  return `${Math.round(m / 1440)}d ago`
}

function Row({ it, i }: { it: FeedItem; i: number }) {
  const p = PLATFORM[it.platform]
  const showText = it.text && !it.text.startsWith(it.title.replace(/…$/, ''))
  return (
    <motion.li initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(i, 15) * 0.03, duration: 0.25, ease: 'easeOut' }} className="wrap-anywhere space-y-1 px-4 py-3">
      <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-400">
        <Badge tone={p.tone}>{p.label}</Badge>
        <span className="text-zinc-300">{it.source}</span>
        {it.author && <span>· {it.author}</span>}
        <span>· {ago(it.published)}</span>
        {it.also_in.length > 0 && <span className="text-zinc-500">· also in {it.also_in.join(', ')}</span>}
      </div>
      <a href={it.url} target="_blank" rel="noreferrer" className="group inline-flex items-start gap-1 font-medium text-zinc-100 hover:text-accent">
        {it.title}<ExternalLink aria-hidden className="mt-1 size-3 shrink-0 opacity-0 transition group-hover:opacity-70" />
      </a>
      {showText && <p className="text-sm text-zinc-400">{it.text}</p>}
      {it.tags.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {it.tags.map((t) => <Badge key={t} tone={VETO.has(t) ? 'red' : 'neutral'}>{t}</Badge>)}
        </div>
      )}
    </motion.li>
  )
}

/** What news sites, Reddit, StockTwits and Hacker News say about one symbol, newest first. */
export function NewsFeed({ symbol, market, start = 24 }: { symbol: string; market: Market; start?: number }) {
  const [hours, setHours] = useState(WINDOWS.some((w) => w.hours === start) ? start : 24)     // a hand-edited link can't break the page
  const [platform, setPlatform] = useState<FeedPlatform | 'all'>('all')
  const [all, setAll] = useState(false)
  const q = useQuery({ queryKey: ['news-check', market, symbol, hours], queryFn: () => getNewsCheck(market, symbol, hours), staleTime: 600_000 })
  const items = q.data?.items ?? []
  const counts = items.reduce<Record<string, number>>((c, i) => ({ ...c, [i.platform]: (c[i.platform] ?? 0) + 1 }), {})
  const shown = platform === 'all' ? items : items.filter((i) => i.platform === platform)
  const down = (q.data?.sources ?? []).filter((s) => s.status !== 'ok')
  return (
    <Card>
      <CardHeader title={q.data ? `News (${items.length})` : 'News'}
        sub={q.data && <>
          {q.data.sources.filter((s) => s.status === 'ok').map((s) => `${s.name} ${s.count}`).join(', ')}
          {down.length > 0 && <span className="text-amber-300">{q.data.sources.some((s) => s.status === 'ok') && ', '}{down.map((s) => `${s.name}: unavailable`).join(', ')}</span>}
          {q.data.cached && <span className="text-zinc-500"> (cached {minutesSince(q.data.fetched_at)} min ago, refreshes after 10 minutes)</span>}
        </>}
        right={
          <div role="group" aria-label="Time window" className="flex flex-wrap gap-1.5">
            {WINDOWS.map((w) => (
              <ToggleChip key={w.hours} pressed={hours === w.hours} onClick={() => { setAll(false); setPlatform('all'); setHours(w.hours) }}>{w.label}</ToggleChip>
            ))}
          </div>
        } />
      {q.isPending ? <Skeleton className="m-4 h-40" /> : q.isError ? <EmptyState title="Could not load news">{(q.error as Error).message}</EmptyState> : (
        <>
          {Object.keys(counts).length > 1 && (
            <div role="group" aria-label="Filter by platform" className="flex flex-wrap gap-1.5 border-b border-zinc-800/80 px-4 py-2.5">
              <ToggleChip pressed={platform === 'all'} onClick={() => setPlatform('all')} count={items.length}>All</ToggleChip>
              {(Object.keys(PLATFORM) as FeedPlatform[]).filter((p) => counts[p]).map((p) => (
                <ToggleChip key={p} pressed={platform === p} onClick={() => setPlatform(p)} count={counts[p]}>{PLATFORM[p].label}</ToggleChip>
              ))}
            </div>
          )}
          {!shown.length ? <EmptyState title="Nothing in this window">Try a longer window — or this stock is simply quiet.</EmptyState> : (
            <ul key={`${symbol}-${hours}-${platform}`} className="divide-y divide-zinc-800/70">
              {(all ? shown : shown.slice(0, PAGE)).map((it, k) => <Row key={`${it.url}-${k}`} it={it} i={k} />)}
            </ul>
          )}
          {!all && shown.length > PAGE && (
            <div className="border-t border-zinc-800/80 p-3 text-center"><Button variant="ghost" size="sm" onClick={() => setAll(true)}>Show all {shown.length}</Button></div>
          )}
        </>
      )}
    </Card>
  )
}
