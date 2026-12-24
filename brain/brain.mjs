// Crypto Pro always-on brain: keeps every enabled Crypto Pro bot running 24/7 in a headless browser, one tab per bot
// in "brain" mode, so they trade (paper) even when nobody has them open. Each bot's state and trades go to the Crypto
// Pro database through the app's /api/pro endpoints. Every 30 s it opens tabs for new or resumed bots, closes tabs of
// paused or deleted ones, reloads a tab whose heartbeat stopped, and restarts the browser if it dies.
import { readFile } from 'node:fs/promises';
import { chromium } from 'playwright';

const APP = (process.env.TV2_URL || 'http://trading:8000').replace(/\/$/, '');
const pageUrl = (bot) => `${APP}/crypto-pro/index.html?mode=brain&bot=${encodeURIComponent(bot)}`;
const STALE_MS = Number(process.env.BRAIN_STALE_MS || 3 * 60_000);  // no heartbeat for this long → reload that tab
const CHECK_MS = Number(process.env.BRAIN_CHECK_MS || 30_000);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => console.log(new Date().toISOString(), ...a);

// With a password on the app (Admin → Connections), the app writes this key for the brain into data/brain (mounted at
// /auth in docker-compose.yml). It opens Crypto Pro only. No file: no password.
const KEY_FILE = process.env.BRAIN_KEY_FILE || '/auth/token';
const key = async () => { try { return (await readFile(KEY_FILE, 'utf8')).trim(); } catch { return ''; } };

async function getJSON(path) {
  const k = await key();
  const r = await fetch(`${APP}${path}`, k ? { headers: { cookie: `tv2=${k}` } } : {});
  if (r.status === 401) throw new Error('the app has a password and the brain has no valid key: is data/brain mounted at /auth (docker-compose.yml)?');
  if (!r.ok) throw new Error(`HTTP ${r.status} for ${path}`);
  return r.json();
}

async function waitForApp() {
  for (;;) {
    try { await getJSON('/api/health'); return; } catch { /* not up yet */ }
    log('waiting for the app at', APP);
    await sleep(5000);
  }
}

// TRADING-V2 Admin → Advanced settings → "Crypto Pro enabled"; unreachable counts as on (the pages check too)
async function enabled() {
  try { return (await getJSON('/api/pro/enabled')).enabled !== false; } catch { return true; }
}
async function waitUntilEnabled() {
  if (await enabled()) return;
  log('Crypto Pro is switched off in Admin — the brain is idle until it is switched back on');
  while (!(await enabled())) await sleep(CHECK_MS);
  log('Crypto Pro switched back on');
}

async function openBot(browser, bot) {
  const context = await browser.newContext();  // own storage per bot
  const k = await key();
  if (k) await context.addCookies([{ name: 'tv2', value: k, url: APP }]);  // for the app only, never sent to a price source
  const page = await context.newPage();
  const tag = `[${bot.name}]`;
  page.on('pageerror', (e) => log(tag, 'page error:', e.message));
  page.on('console', (m) => { if (m.type() === 'error') log(tag, 'console:', m.text().slice(0, 300)); });
  page.on('crash', () => log(tag, 'page crashed'));
  await page.goto(pageUrl(bot.id), { waitUntil: 'domcontentloaded', timeout: 60_000 });
  log(tag, 'running:', pageUrl(bot.id));
  return { context, page, tag, key: k, lastReload: Date.now(), lastMode: '' };
}

async function runOnce() {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage'] });
  const tabs = new Map();  // bot id → tab
  let saidEmpty = false;
  try {
    for (;;) {
      if (!browser.isConnected()) throw new Error('browser disconnected');
      if (!(await enabled())) return;  // switched off: close the browser, wait outside
      let bots = null;
      try { bots = (await getJSON('/api/pro/bots')).filter((b) => b.enabled); }
      catch (e) { log('could not list the bots:', e.message); }
      if (bots) {
        const want = new Set(bots.map((b) => b.id));
        for (const [id, t] of tabs) {
          if (want.has(id)) continue;
          log(t.tag, 'paused or deleted — tab closed');
          await t.context.close().catch(() => {});
          tabs.delete(id);
        }
        for (const b of bots) {
          if (tabs.has(b.id)) continue;
          try { tabs.set(b.id, await openBot(browser, b)); } catch (e) { log(`[${b.name}] could not open:`, e.message); }
        }
        if (!bots.length && !saidEmpty) log('no enabled bots — create one in TRADING-V2 → Crypto Pro');
        saidEmpty = !bots.length;
      }
      for (const t of tabs.values()) {
        const now = await key();                       // the password was set, changed or removed while the tab was open
        if (now !== t.key) {
          t.key = now;
          if (now) await t.context.addCookies([{ name: 'tv2', value: now, url: APP }]).catch(() => {});
        }
        // 'brain' = trading; 'standby' = another brain is already trading this bot, this one waits to take over
        const mode = await t.page.evaluate(() => (typeof PRO_BRIDGE === 'object' ? PRO_BRIDGE.mode : '?')).catch(() => '?');
        if (mode !== t.lastMode) { log(t.tag, 'mode:', mode === 'standby' ? 'standby (another brain is trading)' : mode); t.lastMode = mode; }
        const tick = await t.page.evaluate(() => window.__proBrainTick || 0).catch(() => 0);
        const since = Date.now() - Math.max(tick, t.lastReload);
        if (since > STALE_MS) {
          log(t.tag, `no heartbeat for ${Math.round(since / 1000)}s — reloading`);
          await t.page.reload({ waitUntil: 'domcontentloaded', timeout: 60_000 }).catch((e) => log(t.tag, 'reload failed:', e.message));
          t.lastReload = Date.now();
        }
      }
      await sleep(CHECK_MS);
    }
  } finally {
    await browser.close().catch(() => {});
  }
}

// a container stop or an update: end at once instead of being killed after ten seconds
for (const signal of ['SIGTERM', 'SIGINT']) process.on(signal, () => { log('stopping'); process.exit(0); });

for (;;) {
  await waitForApp();
  await waitUntilEnabled();
  try { await runOnce(); } catch (e) { log('restarting the browser after:', e.message); }
  await sleep(5000);
}
