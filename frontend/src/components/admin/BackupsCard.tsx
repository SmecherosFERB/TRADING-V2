import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Upload } from 'lucide-react'
import { backupUrl, getBackups, makeBackup, restoreBackup } from '../../lib/api'
import { fmtDateTime } from '../../lib/format'
import type { Backup } from '../../lib/types'
import { useToast } from '../Toast'
import { Button, Card, CardHeader, Skeleton } from '../ui'

const KIND: Record<Backup['kind'], string> = { daily: 'Daily', manual: 'Made by you', 'before-restore': 'Before a restore' }
const size = (b: number) => (b < 1024 * 1024 ? `${Math.max(1, Math.round(b / 1024))} KB` : `${(b / 1024 / 1024).toFixed(1)} MB`)
const OLD = 49 * 3_600_000

/** What can't be downloaded again: trades, settings, signals, the live trial and the bots. One zip a day, to keep elsewhere. */
export function BackupsCard() {
  const qc = useQueryClient()
  const toast = useToast()
  const file = useRef<HTMLInputElement>(null)
  const [all, setAll] = useState(false)
  const q = useQuery({ queryKey: ['backups'], queryFn: getBackups })
  const list = q.data?.backups
  const make = useMutation({
    mutationFn: makeBackup,
    onSuccess: () => { toast('Backup saved'); void qc.invalidateQueries({ queryKey: ['backups'] }) },
    onError: (e) => toast(`Not saved: ${e.message}`, 'error'),
  })
  const restore = useMutation({
    mutationFn: restoreBackup,
    onSuccess: () => { toast('Backup restored. The state from before is in the list, in case you want it back.'); void qc.invalidateQueries() },
    onError: (e) => toast(`Nothing was changed: ${e.message}`, 'error'),
  })
  const picked = (f: File | undefined) => {
    if (file.current) file.current.value = ''
    if (f && window.confirm(`Replace all trades, settings, signals and bots with the ones in “${f.name}”? The present state is saved first.`)) restore.mutate(f)
  }
  const late = list != null && (!list.length || Date.now() - Date.parse(list[0].at) > OLD)
  return (
    <Card>
      <CardHeader title="Backups" sub="Your trades, settings, signals, live trial and bots, saved once a day. Prices are left out (they are downloaded again), and so are the Alpaca and Reddit secrets."
        right={<Button size="sm" variant="secondary" onClick={() => make.mutate()} disabled={make.isPending}>{make.isPending ? 'Saving…' : 'Back up now'}</Button>} />
      <div className="space-y-3 p-4 text-sm">
        {!list ? (q.isError ? <p className="text-rose-400">The list could not be loaded: {q.error.message}</p> : <Skeleton className="h-24" />) : (
          <>
            {late && <p className="text-amber-400">{list.length ? 'The newest backup is more than two days old. “All logs” above says why the daily one failed.' : 'No backup yet. The first one is made two minutes after the app starts.'}</p>}
            {list.length > 0 && (
              <ul className="divide-y divide-zinc-800/60">
                {(all ? list : list.slice(0, 5)).map((b) => (
                  <li key={b.name} className="flex items-center gap-3 py-2">
                    <span className="min-w-0 flex-1">
                      <span className="num text-zinc-100">{fmtDateTime(b.at)}</span>
                      <span className="block text-xs text-zinc-500">{KIND[b.kind]}, {size(b.bytes)}</span>
                    </span>
                    <a href={backupUrl(b.name)} download={b.name} aria-label={`Download the backup of ${fmtDateTime(b.at)}`}
                      className="inline-flex min-h-10 items-center gap-2 rounded-lg px-3 text-accent hover:bg-zinc-800/50 focus-visible:outline-2 focus-visible:outline-accent">
                      <Download className="size-4" />Download</a>
                  </li>
                ))}
              </ul>
            )}
            {list.length > 5 && <Button size="sm" variant="ghost" onClick={() => setAll((x) => !x)}>{all ? 'Show fewer' : `Show all ${list.length}`}</Button>}
            <p className="max-w-prose text-xs text-zinc-500">These files are on the same disk as the app. Download one now and then and keep it on another device: that is the copy that survives a broken disk.</p>
            <input ref={file} type="file" accept=".zip,application/zip" className="sr-only" tabIndex={-1} aria-label="Backup file to restore" onChange={(e) => picked(e.target.files?.[0])} />
            <Button size="sm" variant="secondary" onClick={() => file.current?.click()} disabled={restore.isPending}>
              <Upload className="size-4" />{restore.isPending ? 'Restoring…' : 'Restore from a file'}</Button>
          </>
        )}
      </div>
    </Card>
  )
}
