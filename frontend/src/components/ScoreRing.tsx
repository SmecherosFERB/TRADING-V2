export function scoreColor(score: number) {
  if (score >= 65) return '#34d399'
  if (score >= 45) return '#fbbf24'
  if (score >= 30) return '#fb923c'
  return '#fb7185'
}

export function ScoreRing({ score, size = 72 }: { score: number; size?: number }) {
  const r = (size - 8) / 2
  const c = 2 * Math.PI * r
  const pct = Math.max(0, Math.min(100, score)) / 100
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="shrink-0">
      <circle cx={size / 2} cy={size / 2} r={r} stroke="#27272a" strokeWidth="6" fill="none" />
      <circle cx={size / 2} cy={size / 2} r={r} stroke={scoreColor(score)} strokeWidth="6" fill="none"
        strokeLinecap="round" strokeDasharray={`${c * pct} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      <text x="50%" y="50%" dominantBaseline="central" textAnchor="middle" className="num fill-zinc-100 text-lg font-semibold">
        {Math.round(score)}
      </text>
    </svg>
  )
}
