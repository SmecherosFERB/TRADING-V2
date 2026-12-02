import { Badge } from './ui'
import { STATUS_LABEL } from '../lib/labels'

const tone = { confirmed: 'green', watch: 'amber', no_buy: 'red' } as const

export function StatusBadge({ status }: { status: keyof typeof tone }) {
  return <Badge tone={tone[status]}>{STATUS_LABEL[status]}</Badge>
}
