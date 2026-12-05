# Portfolio risk rules (item 2)

Date: 2026-12-05 · Tool: `backend/scripts/portfolio_lab.py` · Data: 317 stocks, 10 years, enabled long setups, live
exit rule · Rule fixed before the run: [design](../superpowers/specs/2026-12-05-portfolio-risk-and-ease-design.md).

**How the test works:** the stock trades are replayed as a real portfolio:
- at most 8 positions open, one per symbol;
- each trade risks 1R;
- equity counts closed trades.

**Rule:** a variant is adopted only if, in both periods, its MAR (total R ÷ |max drawdown|) is higher and its total R
is at least 90% of the baseline's.

**Decision: neither variant is adopted.** Today's rules (8 positions, 2 per sector, a 6% open-risk cap) stay.
- **Correlation filter** (skip a BUY that moves with a holding, correlation ≥ 0.8): better in the last 3 years
  (+61R vs +52R, MAR 3.19 vs 2.73), slightly worse in the older years (MAR 3.21 vs 3.31). The Positions page still
  warns about such BUYs; the warning is information, not a block.
- **Drawdown brake** (half size while 10R below the peak): smaller drawdowns (−16R vs −19R recent, −26R vs −38R
  older), but it gave up 44% of the older years' profit (+70R vs +124R).

## Results
| Variant | Period | Trades | Total R | Max drawdown (R) | MAR | Adopted |
|---|---|---:|---:|---:|---:|---|
| baseline | older | 628 | +124.2 | -37.5 | 3.31 |  |
| baseline | recent | 276 | +52.0 | -19.0 | 2.73 |  |
| correlation filter | older | 630 | +119.7 | -37.3 | 3.21 | no |
| correlation filter | recent | 274 | +61.0 | -19.1 | 3.19 | no |
| drawdown brake | older | 628 | +70.2 | -26.1 | 2.69 | no |
| drawdown brake | recent | 276 | +52.5 | -16.4 | 3.21 | no |
