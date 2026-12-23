import { useMutation } from '@tanstack/react-query'
import { BellRing } from 'lucide-react'
import { sendTestAlert } from '../../lib/api'
import { useToast } from '../Toast'
import { Button, Card, CardHeader } from '../ui'

/** Phone alerts through ntfy: how to set them up, and a test push (design 2026-12-23, G6). */
export function AlertsCard() {
  const toast = useToast()
  const test = useMutation({
    mutationFn: sendTestAlert,
    onSuccess: () => toast('Test alert sent — check your phone'),
    onError: (e) => toast((e as Error).message, 'error'),
  })
  return (
    <Card>
      <CardHeader title="Phone alerts"
        sub="One push after each run when there is news: portfolio trades to place, new BUYs, SELL alerts on your positions, a failed run or frozen price data."
        right={<Button size="sm" variant="secondary" onClick={() => test.mutate()} disabled={test.isPending}><BellRing className="size-4" />Send a test alert</Button>} />
      <ol className="list-decimal space-y-1 p-4 pl-8 text-sm text-zinc-300">
        <li>Install the free <b>ntfy</b> app on your phone.</li>
        <li>Subscribe to a topic name only you know — long and random, like a password (anyone with the name can read it).</li>
        <li>Paste the same name in “Phone alerts: ntfy topic” below, save, then press “Send a test alert”.</li>
      </ol>
    </Card>
  )
}
