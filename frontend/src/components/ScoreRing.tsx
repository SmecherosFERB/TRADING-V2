import { motion } from 'motion/react'
import { useCountUp } from './motion'

export function scoreColor(score: number) {
  if (score >= 65) return '#3ddc97'
  if (score >= 45) return '#f5b83d'
  if (score >= 30) return '#fb923c'
  return '#fb7185'
}

/** A gauge that sweeps to the score (and counts up) when it appears or changes. */
export function ScoreRing({ score, size = 72 }: { score: number; size?: number }) {
  const r = (size - 8) / 2
  const c = 2 * Math.PI * r
  const pct = Math.max(0, Math.min(100, score)) / 100
  const color = scoreColor(score)
  const shown = useCountUp(score, 1.1)
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="shrink-0" aria-hidden>
      <circle cx={size / 2} cy={size / 2} r={r} stroke="#24313a" strokeWidth="6" fill="none" />
      {[25, 50, 75].map((t) => (
        <line key={t} x1={size / 2} y1={4} x2={size / 2} y2={9} stroke="#0e1417" strokeWidth="1.5"
          transform={`rotate(${t * 3.6} ${size / 2} ${size / 2})`} />
      ))}
      <motion.circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth="6" fill="none" strokeLinecap="round"
        strokeDasharray={`${c} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`}
        initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - pct) }}
        transition={{ duration: 1.1, ease: [0.22, 1, 0.36, 1] }}
        style={{ filter: `drop-shadow(0 0 6px ${color}55)` }} />
      <text x="50%" y="50%" dominantBaseline="central" textAnchor="middle" className="num fill-zinc-100 text-lg font-semibold">
        {Math.round(shown)}
      </text>
    </svg>
  )
}
