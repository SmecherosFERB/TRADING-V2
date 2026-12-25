/** Every kind of method that was tested, with what became of it. Figures: docs/superpowers/specs/2026-12-23-new-edges-program.md */
export type Place = 'used' | 'trial' | 'out'
export interface Method { name: string; place: Place; older: number | null; recent: number | null; why: string }

export const TRIED = 135
export const SPY = { older: 0.56, recent: 0.82 }

export const METHODS: Method[] = [
  { name: 'Core book: 9 funds and 2 coins, checked weekly', place: 'used', older: 0.44, recent: 0.77, why: 'Half the drops of SPY, and it also held up on 1987 to 2007, which nobody had tested. Alone it earns less than SPY.' },
  { name: 'Bitcoin and Ethereum trend, 28 days', place: 'used', older: 1.35, recent: 0.95, why: 'The rule also worked on Bitcoin before 2018 and on 388 other coins. How much coins will still rise is unknown, so it gets a tenth.' },
  { name: 'Nasdaq intraday: moves out of the usual range', place: 'trial', older: 1.12, recent: 0.95, why: 'Good since 2011 and in eight unseen months of 2026, too weak from 2007 to 2011.' },
  { name: 'Ahead of funds that must rebalance', place: 'trial', older: 0.84, recent: 0.24, why: 'Twenty years of profit, much weaker since 2023.' },
  { name: 'Calm markets: selling fear through the VIX', place: 'trial', older: 0.81, recent: 0.06, why: 'About nothing since 2023, with a worst drop of 36%.' },
  { name: 'Bitcoin and Ethereum, nine trends together', place: 'trial', older: 1.35, recent: 0.32, why: 'Good before 2024, weak since.' },
  { name: 'Daily buy signals, stocks and crypto', place: 'out', older: null, recent: null, why: 'No better than random stocks or coins bought the same day, over 41,000 trades. Shown to watch, without money.' },
  { name: 'Strongest coins (crypto momentum)', place: 'out', older: 0.68, recent: -0.79, why: 'The old profit came from leaving out coins that died.' },
  { name: 'Collecting crypto funding payments', place: 'out', older: 6.39, recent: 0.15, why: 'It was excellent until everybody did it.' },
  { name: 'Stock picking by momentum, low risk or reversal', place: 'out', older: null, recent: null, why: 'Six versions on every US stock, dead ones included. None beat simply holding the same 500 reliably.' },
  { name: 'Cheap US stocks: alone, profitable ones only, or with the fastest risers', place: 'out', older: 0.35, recent: 1.09, why: 'Ahead of the market from 1963 to 2006 and again since 2024, behind it from 2007 to 2023, all three ways. The page Find lists such stocks for your own research.' },
  { name: 'Buying after good company news', place: 'out', older: 0.04, recent: -0.40, why: 'Nothing left after costs.' },
  { name: 'Intraday moves in ten markets', place: 'out', older: 0.65, recent: -0.38, why: 'The effect is real, but smaller than the cost of trading it.' },
  { name: 'A momentum or quality fund instead of SPY', place: 'out', older: null, recent: null, why: 'Inside the Core book momentum was better until 2017 and worse since; quality the other way round.' },
  { name: 'Bonds and stocks by the economy: yield curve, unemployment', place: 'out', older: null, recent: null, why: 'The yield curve changed nothing. Unemployment helped the Core book for thirty years and hurt it since 2018.' },
  { name: '60% stocks and 40% bonds instead of the Core book, next to the crypto trend', place: 'out', older: 0.90, recent: 0.87, why: 'As good or better since 2018, but only looked at after that was known. Between 2007 and 2009 this mix fell 30%, the Core book 12%.' },
  { name: 'The Core book without its coins, next to the crypto trend', place: 'out', older: 0.81, recent: 0.90, why: 'No clear difference, and only looked at afterwards.' },
  { name: 'The Core book in funds that take the dollar out (EUR hedged)', place: 'out', older: null, recent: null, why: 'Better for a euro account until 2012, worse since 2013.' },
  { name: 'Two averages on daily Bitcoin and Ether, no leverage', place: 'out', older: null, recent: null, why: 'Ahead of holding the coins, but it still fell 71%. A preset for Crypto Pro bots; the account already follows a coin trend.' },
  { name: 'Turn of the month', place: 'out', older: 0.37, recent: 0.36, why: 'Worse than holding SPY all month.' },
  { name: 'The day before the Fed speaks', place: 'out', older: 0.74, recent: 0.44, why: 'Close, but it lost 0.6% on the six meetings of 2026 that nobody had looked at.' },
  { name: 'Around Treasury auctions', place: 'out', older: 0.36, recent: 0.74, why: 'Too small to stand alone, and good only lately.' },
  { name: 'Holding stocks only overnight', place: 'out', older: 0.47, recent: 0.82, why: 'Two trades every day: at double costs half of the gain above T-bills is gone.' },
  { name: 'Selling options on the S&P 500', place: 'out', older: 0.39, recent: 0.71, why: 'Only its share of the stock market, and nothing on top.' },
]
