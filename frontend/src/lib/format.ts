const nf = (opts: Intl.NumberFormatOptions) => new Intl.NumberFormat('ro-RO', opts)

type Num = number | null | undefined

export function fmtR(x: Num): string {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  const s = nf({ minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(Math.abs(x))
  return `${x >= 0 ? '+' : '-'}${s}R`
}

export function fmtPrice(x: Num): string {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  const a = Math.abs(x)
  if (a >= 1000) return nf({ maximumFractionDigits: 0, useGrouping: true }).format(x)
  if (a >= 1) return nf({ minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(x)
  return nf({ maximumSignificantDigits: 4 }).format(x)
}

export function fmtPct(x: Num, digits = 0): string {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  return nf({ style: 'percent', minimumFractionDigits: digits, maximumFractionDigits: digits })
    .format(x)
    .replace(/\s/g, '')
}

export function fmtMoney(x: Num): string {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  return nf({ maximumFractionDigits: 0, useGrouping: true }).format(x)
}

export function fmtQty(x: Num, market: string): string {
  if (x === null || x === undefined) return '—'
  return market === 'crypto' ? nf({ maximumFractionDigits: 6 }).format(x) : nf({ maximumFractionDigits: 0 }).format(x)
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)
  return d.toLocaleDateString('ro-RO', { day: '2-digit', month: 'short', year: 'numeric' })
}

export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('ro-RO', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
}
