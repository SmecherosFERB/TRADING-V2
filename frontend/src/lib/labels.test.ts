import { CHECK_LABEL, ENTRIES_LABEL, OUTCOME_LABEL, SETUP_LABEL, STATUS_LABEL } from './labels'

test('every status, setup and entries key has an English label', () => {
  expect(STATUS_LABEL).toEqual({ confirmed: 'Confirmed', watch: 'Watch', no_buy: 'No buy' })
  expect(Object.keys(SETUP_LABEL).sort()).toEqual(['break_retest', 'break_retest_short', 'breakdown', 'failed_rally', 'gap_up', 'high52', 'momentum_burst', 'pullback', 'vcp'])
  expect(ENTRIES_LABEL).toEqual({ yes: 'Entries allowed', reduced: 'Reduced entries', no: 'No new entries' })
  expect(OUTCOME_LABEL).toEqual({
    pending: 'Waiting for entry', open: 'In progress', target: 'Target hit', stop: 'Stop hit',
    expired: 'Expired', not_triggered: 'Not triggered', trail: 'Trailing exit',
  })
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
