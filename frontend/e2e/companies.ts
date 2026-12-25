/** Made-up companies for the page Find: the browser tests don't ask the internet. */
const checks = { profit: 'Made a profit', cash: 'Took in more cash than it spent', debt: 'Debt it could pay off', piotroski: 'Piotroski' }

export const company = (symbol: string, listed: number | null) => ({
  symbol, name: `${symbol} International Holdings Corporation Class A Ordinary Shares`, sector: listed && listed % 4 === 0 ? 'Finance' : 'Retail Trade', industry: 'Food: Specialty/Candy and Other Things', country: 'United States', place: 'United States', currency: 'USD',
  price: 27.36, worth: 98.4e9, cheap: listed ? 99 - listed : 40, cheap_in_sector: 90, sound: listed != null, rising: listed === 3, listed, operating_yield: 0.104, cash_yield: -0.202, profit_yield: 0.1165, book_yield: 0.95,
  peers: 'Retail Trade', peer_price: 49.14, dividend: 4.8, year: -30.4, debt_years: 2.3, piotroski: 6, sales_growth: 1.2, on_assets: 5.5,
  checks: { profit: true, cash: listed ? true : false, debt: null, piotroski: listed ? true : ('unknown' as const) },
  notes: ['The price fell 30% in a year. Cheap stocks often get cheaper first, and sometimes for a good reason.'],
})
const figures = (year: number) => ({ year, sharpe: 0.5, worst: -0.545 })
const years = (cheap: number, market: number) => ({ cheap: figures(cheap), profitable: figures(cheap), strong_too: figures(cheap), market: figures(market) })

export const undervalued = {
  as_of: '2026-12-24T21:30:00+00:00', region: 'us', places: [], compared: 1964, sound: 850, checks,
  rows: [...Array.from({ length: 20 }, (_, i) => company(`AB${String.fromCharCode(65 + i)}`, i + 1)), ...Array.from({ length: 60 }, (_, i) => company(`ZZ${i}`, null))],
  test: { from: '1963-07', to: '2026-10', source: 'Kenneth R. French Data Library', periods: { '1963–1989': years(0.155, 0.107), '1990–2006': years(0.163, 0.109), '2007–now': years(0.089, 0.109) },
    whole: years(0.136, 0.108), recent: { from: '2024-01', ...years(0.236, 0.188) }, ahead: { cheap: { '10': 0.77 }, profitable: { '10': 0.75 } },
    europe: { from: '1990-07', to: '2026-10', ahead: 0.467, periods: { '1990–2006': { cheap: figures(0.124), market: figures(0.105) }, '2007–now': { cheap: figures(0.047), market: figures(0.052) } }, whole: { cheap: figures(0.081), market: figures(0.076) } } },
  followed: { lists: [
    { month: '2027-01', on: '2027-01-04', stocks: 2, priced: 2, made: 0.03, beside: 0.01, symbols: [{ symbol: 'ABA', name: 'A', made: 0.04 }, { symbol: 'NEW', name: 'N', made: 0.02 }] },
    { month: '2026-12', on: '2026-12-28', stocks: 2, priced: 1, made: 0.012, beside: 0.02, symbols: [{ symbol: 'ABA', name: 'A', made: 0.012 }, { symbol: 'GONE', name: 'G', made: null }] },
  ], ahead: 1, of: 2, judged_after: 12, beside: 'SPY' },
}

const local = (symbol: string, listed: number | null, place: string, currency: string, price: number) => ({ ...company(symbol, listed), place, currency, price, peer_price: price * 1.5, worth: 0.6e9 })
export const europe = { ...undervalued, region: 'europe', compared: 2099, sound: 858, places: ['Germany', 'Romania', 'United Kingdom'],
  rows: [local('GYC.DE', 1, 'Germany', 'EUR', 8.84), local('FGP.L', 2, 'United Kingdom', 'GBX', 230.6), local('EL.RO', null, 'Romania', 'RON', 49.7)], followed: { lists: [], ahead: 0, of: 0, judged_after: 12, beside: 'VGK' } }
