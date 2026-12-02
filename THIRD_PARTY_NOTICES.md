# Third-party notices

TRADING-V2 ports ideas and logic from the following MIT-licensed projects. Their copyright notices
are reproduced as required by the MIT License.

| Project | What was ported | Where |
|---|---|---|
| [tradermonty/claude-trading-skills](https://github.com/tradermonty/claude-trading-skills) | Market-regime methodology (breadth, uptrend ratio, distribution days, Follow-Through Day, exposure ceiling), crypto-regime components, VCP / momentum-burst / trend-template rules, position sizing, backtest methodology; public breadth CSV endpoints | `backend/app/engine/regime_*.py`, `backend/app/engine/setups/*`, `backend/app/engine/plan.py`, `backend/app/providers/macro.py` |
| [ErTasselli/OpenTerminal](https://github.com/ErTasselli/OpenTerminal) | Choice of free data sources and fallback chains (TradingView scanner, Yahoo, Stooq, Binance, CoinGecko, FRED); dark terminal visual style | `backend/app/providers/*`, `frontend/` |
| [Jakeschincariol/day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill) | "Time Machine" idea: replay every past occurrence of a setup plus Monte Carlo odds (reimplemented on daily bars) | `backend/app/engine/odds.py` |

All code in this repository was written fresh; no files were copied verbatim.

---

MIT License — Copyright (c) the respective authors of the projects listed above.

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
associated documentation files (the "Software"), to deal in the Software without restriction,
including without limitation the rights to use, copy, modify, merge, publish, distribute,
sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT
NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES
OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
