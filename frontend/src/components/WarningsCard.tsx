import { AlertTriangle } from 'lucide-react'
import { Card, CardHeader } from './ui'

export function WarningsCard({ warnings }: { warnings: { code: string; text: string }[] }) {
  if (!warnings.length) return null
  return (
    <Card className="border-amber-500/30">
      <CardHeader title="Warnings" />
      <ul className="space-y-2 p-4 text-sm text-amber-200/90">
        {warnings.map((w) => (
          <li key={w.code} className="flex gap-2"><AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-400" />{w.text}</li>
        ))}
      </ul>
    </Card>
  )
}
