import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmtDate, fmtR } from '../lib/format'

export function EquityChart({ data }: { data: { date: string; cum_r: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <AreaChart data={data} margin={{ top: 10, right: 16, bottom: 0, left: 0 }}>
        <defs>
          <linearGradient id="eq" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--color-emerald-400)" stopOpacity={0.35} />
            <stop offset="100%" stopColor="var(--color-emerald-400)" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke="var(--color-zinc-800)" strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="date" tickFormatter={(d) => fmtDate(d)} stroke="var(--color-zinc-500)" fontSize={11} minTickGap={40} />
        <YAxis tickFormatter={(v) => `${v}R`} stroke="var(--color-zinc-500)" fontSize={11} width={44} />
        <Tooltip contentStyle={{ background: 'var(--color-zinc-900)', border: '1px solid var(--color-zinc-700)', color: 'var(--color-zinc-200)', borderRadius: 8 }}
          labelFormatter={(d) => fmtDate(String(d))} formatter={(v) => [fmtR(Number(v)), 'Cumulative R']} />
        <Area type="monotone" dataKey="cum_r" stroke="var(--color-emerald-400)" strokeWidth={2} fill="url(#eq)" />
      </AreaChart>
    </ResponsiveContainer>
  )
}
