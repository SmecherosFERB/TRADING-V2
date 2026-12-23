import { useQuery } from '@tanstack/react-query'
import { Download, ShieldCheck, ShieldAlert } from 'lucide-react'
import { getJournalCheck, journalCsvUrl } from '../lib/api'
import { fmtDateTime } from '../lib/format'
import { Card, buttonClass } from './ui'

/** The signal journal: every signal and result saved before it is shown, chained by SHA-256, never editable. */
export function JournalCard() {
  const q = useQuery({ queryKey: ['journal-check'], queryFn: getJournalCheck })
  const d = q.data
  if (!d) return null
  return (
    <Card className="flex flex-wrap items-center gap-4 p-4">
      {d.ok ? <ShieldCheck className="size-6 shrink-0 text-emerald-400" /> : <ShieldAlert className="size-6 shrink-0 text-rose-400" />}
      <div className="min-w-0 flex-1">
        <h3 className="text-sm font-semibold text-zinc-100">Signal journal {d.ok ? '— intact' : '— BROKEN'}</h3>
        <p className="text-xs text-zinc-400">
          {d.n === 0 ? 'Every signal and every result will be saved here before it is shown, chained by SHA-256 and never editable.'
            : d.ok ? `${d.n.toLocaleString('en-US')} entries since ${fmtDateTime(d.first)}, each signal and result saved before it was shown and chained to the one before. None was changed afterwards.`
              : `Entry #${d.broken_at} was changed after it was written: the record from there on can't be trusted.`}
          {d.last_hash && <span className="ml-1 font-mono text-[11px] text-zinc-500" title={d.last_hash}>Last fingerprint {d.last_hash.slice(0, 12)}…</span>}
        </p>
      </div>
      {d.n > 0 && <a href={journalCsvUrl} download className={buttonClass('secondary', 'sm')}><Download className="size-4" />Download CSV</a>}
    </Card>
  )
}
