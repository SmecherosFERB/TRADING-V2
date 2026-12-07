// Crypto Pro always-on brain: keeps the Crypto Pro page running 24/7 in a headless browser, in "brain" mode, so it
// trades (paper) even when nobody has it open. Its state and every trade go to the Crypto Pro database through the
// app's /api/pro endpoints. A watchdog reloads the page if its heartbeat stops and restarts the browser if it dies.
import { chromium } from 'playwright';

const APP = (process.env.TV2_URL || 'http://trading:8000').replace(/\/$/, '');
const PAGE = `${APP}/crypto-pro/index.html?mode=brain`;
const STALE_MS = Number(process.env.BRAIN_STALE_MS || 3 * 60_000);  // no heartbeat for this long → reload
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => console.log(new Date().toISOString(), ...a);

async function waitForApp() {
  for (;;) {
    try {
      const r = await fetch(`${APP}/api/health`);
      if (r.ok) return;
    } catch { /* not up yet */ }
    log('waiting for the app at', APP);
    await sleep(5000);
  }
}

// TRADING-V2 Admin → Advanced settings → "Crypto Pro enabled"; unreachable counts as on (the page checks too)
async function enabled() {
  try { const r = await fetch(`${APP}/api/pro/enabled`); return !r.ok || (await r.json()).enabled !== false; }
  catch { return true; }
}
async function waitUntilEnabled() {
  if (await enabled()) return;
  log('Crypto Pro is switched off in Admin — the brain is idle until it is switched back on');
  while (!(await enabled())) await sleep(30_000);
  log('Crypto Pro switched back on');
}

async function runOnce() {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage'] });
  try {
    const page = await (await browser.newContext()).newPage();
    page.on('pageerror', (e) => log('page error:', e.message));
    page.on('console', (m) => { if (m.type() === 'error') log('console:', m.text().slice(0, 300)); });
    page.on('crash', () => log('page crashed'));
    await page.goto(PAGE, { waitUntil: 'domcontentloaded', timeout: 60_000 });
    log('brain running:', PAGE);
    let lastReload = Date.now(), lastMode = '';
    for (;;) {
      await sleep(30_000);
      if (!browser.isConnected()) throw new Error('browser disconnected');
      if (!(await enabled())) return;  // switched off: close the browser, wait outside
      // 'brain' = trading; 'standby' = another brain is already trading, this one waits to take over
      const mode = await page.evaluate(() => (typeof PRO_BRIDGE === 'object' ? PRO_BRIDGE.mode : '?')).catch(() => '?');
      if (mode !== lastMode) { log('mode:', mode === 'standby' ? 'standby (another brain is trading)' : mode); lastMode = mode; }
      const tick = await page.evaluate(() => window.__proBrainTick || 0).catch(() => 0);
      const since = Date.now() - Math.max(tick, lastReload);
      if (since > STALE_MS) {
        log(`no heartbeat for ${Math.round(since / 1000)}s — reloading the page`);
        await page.reload({ waitUntil: 'domcontentloaded', timeout: 60_000 }).catch((e) => log('reload failed:', e.message));
        lastReload = Date.now();
      }
    }
  } finally {
    await browser.close().catch(() => {});
  }
}

for (;;) {
  await waitForApp();
  await waitUntilEnabled();
  try { await runOnce(); } catch (e) { log('restarting the browser after:', e.message); }
  await sleep(5000);
}
