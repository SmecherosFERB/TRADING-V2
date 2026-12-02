import { useQuery } from '@tanstack/react-query'
import { getBars } from '../lib/api'

export function Sparkline({ id, width = 96, height = 28 }: { id: number; width?: number; height?: number }) {
  const { data } = useQuery({ queryKey: ['bars', id, 60], queryFn: () => getBars(id, 60), staleTime: 5 * 60_000 })
  if (!data || data.length < 2) return <div style={{ width, height }} />
  const closes = data.map((b) => b.close)
  const min = Math.min(...closes)
  const max = Math.max(...closes)
  const pts = closes
    .map((c, i) => `${(i / (closes.length - 1)) * width},${height - ((c - min) / (max - min || 1)) * (height - 2) - 1}`)
    .join(' ')
  const up = closes[closes.length - 1] >= closes[0]
  return (
    <svg width={width} height={height} aria-hidden>
      <polyline points={pts} fill="none" stroke={up ? '#34d399' : '#fb7185'} strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  )
}
