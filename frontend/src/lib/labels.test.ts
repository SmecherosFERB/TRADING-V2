import { CHECK_LABEL, ENTRIES_LABEL, OUTCOME_LABEL, SETUP_LABEL, STATUS_LABEL } from './labels'

test('every status, setup and entries key has a Romanian label', () => {
  expect(STATUS_LABEL).toEqual({ confirmed: 'Confirmat', watch: 'Urmărit', no_buy: 'Nu cumpăra' })
  expect(Object.keys(SETUP_LABEL).sort()).toEqual(['high52', 'momentum_burst', 'pullback', 'vcp'])
  expect(ENTRIES_LABEL.reduced).toBe('Intrări reduse')
  expect(OUTCOME_LABEL.not_triggered).toBe('Neactivat')
})

test('every backend check key has a label', () => {
  const keys = [
    'new_high', 'volume_expansion', 'strong_close',
    'uptrend', 'sma50_rising', 'above_sma200', 'ema_touch', 'reversal_candle', 'real_pullback',
    'trend_template', 'contractions', 'tight_last', 'near_pivot', 'volume_dry_up',
    'big_move', 'tight_base',
  ]
  for (const k of keys) expect(CHECK_LABEL[k]).toBeTruthy()
})
