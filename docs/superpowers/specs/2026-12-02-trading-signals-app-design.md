# TRADING-V2 — Aplicație personală de semnale swing (acțiuni SUA + crypto)

Data: 2026-12-02 · Status: **draft, așteaptă aprobare**

## 1. De ce și pentru cine

O aplicație **doar pentru uz personal** care, în fiecare zi după închiderea pieței, îmi spune:
1. dacă piața (acțiuni SUA și crypto) permite intrări noi;
2. ce setup-uri swing (ținere zile–săptămâni) au apărut azi, cu intrare, stop, țintă și mărime de poziție;
3. **cât de bune au fost istoric** exact acele setup-uri (probabilitate reală, nu promisă);
4. **cât de bune sunt semnalele aplicației în realitate**, măsurat automat din ziua 1.

Scopul este acuratețe *măsurată*: fiecare semnal este urmărit până la rezultat, iar statisticile
reale stau la vedere. Decizia de a intra în trade rămâne la mine.

## 2. Obiective, non-obiective, anti-obiective

**Obiective**
- Semnale zilnice pentru acțiuni SUA (univers lichid) și top crypto, orizont swing, grafic zilnic.
- Filtru de regim de piață care blochează/limitează semnalele când piața e proastă.
- Probabilitate istorică per semnal („Time Machine” pe date zilnice).
- Urmărire automată a fiecărui semnal (țintă / stop / expirare, R, MFE/MAE) + pagină de statistici.
- Interfață web modernă, dark, rapidă, în limba română.
- Doar surse de date **gratuite**, fără chei obligatorii.

**Non-obiective (acum)**
- Intraday, scalping, date în timp real.
- Multi-user, conturi, găzduire publică.
- Forex, opțiuni, futures.

**Anti-obiective (ar face proiectul un eșec chiar dacă „merge”)**
- Plasare automată de ordine la broker.
- Afișarea unei „acuratețe” care nu provine din rezultate reale sau dintr-un test istoric fără look-ahead bias.
- Dependența de o singură sursă de date (o sursă căzută nu are voie să golească dashboard-ul).
- Chei API plătite necesare pentru funcțiile de bază.

## 3. Constrângeri

- Rulează local pe calculatorul meu (`docker compose up` sau scripturi `make`/`npm`/`uv`), și pe Windows.
- Datele gratuite sunt neoficiale, cu limite de rată și pot întârzia → cache local + lanțuri de fallback.
- Licențe: preluăm cod doar din proiecte MIT/Apache, cu atribuire în `THIRD_PARTY_NOTICES.md`.

## 4. Abordări considerate

| # | Abordare | Pro | Contra |
|---|---|---|---|
| **A (aleasă)** | **Backend Python (FastAPI) + frontend React/TypeScript** | Refolosim direct logica Python din `claude-trading-skills`; ecosistem quant (pandas/numpy); UI modern fără compromisuri | Două limbaje |
| B | Fork OpenTerminal (Node/TS) + motor de semnale în TS | UI gata repede | Toată analiza rescrisă în TS; ecosistem quant slab |
| C | Doar Python + Streamlit | Cel mai rapid | Arată a unealtă internă, nu „interfață modernă” |

Alegerea A a fost decizia mea (utilizatorul a delegat partea tehnică). Din B păstrăm *ideile*:
lanțurile de surse de date și stilul vizual al OpenTerminal.

## 5. Ce preluăm din proiectele analizate

| Sursă (licență) | Ce preluăm | Cum |
|---|---|---|
| `tradermonty/claude-trading-skills` (MIT) | Regim piață (breadth, uptrend ratio, distribution days, FTD, exposure ceiling), regim crypto, logica VCP, momentum burst, PEAD, position sizer, metodologie backtest, postmortem | Portare în modulele noastre, rescriind accesul la date de pe FMP pe surse gratuite |
| `ErTasselli/OpenTerminal` (MIT) | Lista de surse gratuite + fallback (TradingView scanner, Nasdaq, Yahoo, Stooq, Binance, CoinGecko, FRED, Forex Factory, RSS) și stilul UI | Portare provideri în Python; inspirație vizuală |
| `Jakeschincariol/day-trader-skill` (MIT) | Ideea „Time Machine”: replay al tuturor aparițiilor trecute ale setup-ului + Monte Carlo | Reimplementat pe lumânări zilnice |
| `mvanhorn/last30days-skill` (MIT) | Sentiment/catalizator: StockTwits, Reddit, Polymarket | Modul ușor propriu (StockTwits + știri RSS) în pipeline; `last30days` ca „deep dive” opțional la cerere (faza 3) |
| `cporter202/stock-market-signal-automation` (MIT, doar idei) | Statusuri semnal + înregistrarea tuturor rezultatelor, inclusiv pierderi | Concept |

Nu folosim: QuantDinger, freqtrade, LuxAlgo/Vela, plannotator (în aplicație).

## 6. Arhitectură

```
                ┌──────────────── backend (Python 3.12, FastAPI) ────────────────┐
 surse gratuite │ providers/  →  cache (SQLite + Parquet)  →  engine/            │
 Yahoo, Stooq,  │   stocks: yfinance → Stooq;  univers: TradingView scanner      │
 TradingView,   │   crypto: Binance klines → CoinGecko                            │
 Binance,       │   macro: FRED; breadth: CSV-uri publice TraderMonty             │
 CoinGecko,     │   știri: Yahoo RSS → Google News RSS; sentiment: StockTwits     │
 FRED, RSS ...  │                                                                 │
                │ engine/regime   engine/setups   engine/odds   engine/scoring    │
                │ engine/plan (stop/țintă/mărime)  engine/tracker (rezultate)     │
                │ scheduler (APScheduler): rulare zilnică automată                │
                │ api/ (REST JSON)                                                │
                └───────────────────────────────┬─────────────────────────────────┘
                                                │
                ┌──────────── frontend (React + Vite + TypeScript) ───────────────┐
                │ Tailwind + shadcn/ui, TanStack Query, lightweight-charts,       │
                │ Recharts pentru statistici; dark mode implicit; limba română    │
                └─────────────────────────────────────────────────────────────────┘
```

### 6.1 Pipeline zilnic

Rulează automat (scheduler în backend, dacă aplicația e pornită) și manual (buton „Rulează acum”):
- **Acțiuni:** după închiderea NYSE (~23:15 ora României; folosește calendarul bursier, sare peste sărbători).
- **Crypto:** după închiderea lumânării zilnice (00:00 UTC + 15 min).
- La pornire, dacă ultima rulare e mai veche decât ultima închidere, rulează imediat (catch-up).

Pași: actualizare univers → descărcare/actualizare OHLCV (incremental) → regim → setup-uri →
probabilitate istorică → sentiment/catalizator pe shortlist → scor + status → plan → salvare →
actualizare rezultate pentru semnalele deschise.

### 6.2 Univers

- **Acțiuni:** din TradingView scanner (fallback: listă statică S&P 500 + Nasdaq 100 inclusă în repo):
  preț > 10 $, volum mediu zilnic în dolari > 20 M$, fără ETF-uri cu levier. Țintă: ~800–1.500 tickere.
  Utilizatorul poate adăuga o listă proprie (watchlist).
- **Crypto:** top 100 după capitalizare (CoinGecko), fără stablecoin-uri și wrapped tokens, doar cele cu
  pereche USDT pe Binance.

### 6.3 Regim de piață (`engine/regime`)

Produce pentru fiecare piață: scor 0–100, zonă (Risk-on / Neutru / Prudent / Risk-off),
**plafon de expunere** (%) și „intrări noi permise: da / redus / nu”.

- **Acțiuni:** breadth (CSV public TraderMonty), uptrend ratio (CSV public), trend SPY/QQQ față de
  medii 50/200, distribution days pe SPY/QQQ (O'Neil), Follow-Through Day, VIX (FRED).
  Ponderare + redistribuire când lipsește o componentă (ca în proiectul sursă), cu indicator de
  încredere (scăzută dacă lipsesc componente critice).
- **Crypto:** portare `crypto-regime-analyzer` (trend BTC, breadth altcoin, dominanță BTC, funding,
  drawdown/volatilitate, momentum).

### 6.4 Setup-uri (`engine/setups`)

Fiecare setup e o funcție pură `detect(bars) -> list[Candidate]` cu reguli fixe, fără discreție,
care folosește doar date până la ziua curentă inclusiv.

| Setup | Piețe | Esență |
|---|---|---|
| VCP / bază strânsă (Minervini) | acțiuni, crypto | Trend template + contracții succesive + breakout pe volum |
| Momentum burst (Stockbee) | acțiuni, crypto | +4% (crypto: prag ajustat la volatilitate) pe volum mai mare după consolidare |
| Pullback în trend | acțiuni, crypto | Trend ascendent (50 > 200, panta pozitivă), revenire la EMA 20/50, lumânare de reversal |
| Breakout maxim 52 săpt. | acțiuni, crypto | Închidere peste maximul de 52 săpt. pe volum > 1,5× media |
| PEAD (faza 2) | acțiuni | Gap post-earnings + pullback + breakout |

Toate pragurile stau într-un fișier de configurare, nu în cod.

### 6.5 Probabilitate istorică — „Time Machine” (`engine/odds`)

Pentru fiecare candidat:
1. **Istoric pe simbol:** găsește toate zilele din trecut (până la 10 ani) în care *același* detector
   ar fi semnalat pe acel simbol. Simulează: intrare la deschiderea zilei următoare, stopul și ținta
   calculate cu aceleași reguli ca azi, ieșire la stop / țintă / expirare (implicit 20 de zile).
   Dacă într-o zi sunt atinse și stopul și ținta, se consideră **stop** (pesimist).
2. **Istoric pe setup (tot universul):** aceeași simulare pe toate simbolurile, din tabelă precalculată
   (recalculată săptămânal), filtrată pe regimul de piață de atunci.
3. **Monte Carlo:** 10.000 de traiectorii bootstrap din randamentele zilnice ale simbolului →
   probabilitatea țintă-înainte-de-stop.

Afișează: rată de câștig, R mediu, expectanță, număr de cazuri. Sub 10 cazuri → eticheta
„eșantion mic”, iar componenta nu contează în scor. Include costuri/slippage (acțiuni 0,1%, crypto 0,2% dus-întors).

### 6.6 Sentiment și catalizator (`engine/sentiment`)

Doar pe shortlist (≤ 30 simboluri pe zi):
- StockTwits: % bullish și volumul de mesaje față de media pe 30 de zile (aglomerare).
- Știri: titluri din ultimele 7 zile (Yahoo RSS → Google News RSS), etichetate prin cuvinte cheie:
  earnings, guidance, M&A, FDA, ofertă de acțiuni/diluare, proces, investigație, retrogradare.
- **Veto (status „Nu cumpăra”):** earnings în următoarele 5 zile de tranzacționare (acțiuni),
  diluare, investigație sau fraudă în ultimele 7 zile.
- **Aglomerare:** > 85% bullish + volum de mesaje > 3× media → penalizare de scor.

### 6.7 Scor și status (`engine/scoring`)

Scor 0–100 = calitatea setup-ului (30) + forța relativă față de SPY/BTC (20) + expectanța istorică (25)
+ volum/lichiditate (10) + regim (15) ± sentiment (maxim ±10). Ponderile sunt configurabile.

Status:
- **Confirmat:** scor ≥ 70, regimul permite, fără veto, eșantion istoric ≥ 10 cu expectanță > 0.
- **Urmărit:** scor 50–69, sau regim „redus”, sau eșantion mic.
- **Nu cumpăra:** veto, regim „nu”, sau expectanță istorică ≤ 0.

### 6.8 Plan de trade (`engine/plan`)

Intrare = deschiderea următoare / buy-stop peste maximul zilei de semnal (dependent de setup);
stop = sub structură (minimul bazei/lumânării) limitat la 1,5×–3× ATR(14); ținte 2R și 3R;
mărimea poziției = (capital × risc %) / (intrare − stop), plafonată de expunerea permisă de regim.
Capitalul și riscul % se setează în Setări (implicit: 10.000, 1%).

### 6.9 Urmărirea rezultatelor (`engine/tracker`)

Fiecare semnal **Confirmat și Urmărit** este urmărit automat, zilnic: atinge intrarea? → țintă / stop
/ expirare → R realizat, MFE, MAE, numărul de zile. Separat, jurnalul meu: „Am intrat” cu prețul real,
ieșiri parțiale și notițe. Statisticile se calculează din ambele (semnale vs trade-urile mele).

## 7. Interfață

Stil: dark, dens, curat (inspirat de OpenTerminal și terminalele profesionale); verde/roșu doar pentru
direcție; responsive (merge și pe telefon în rețeaua locală). Limba: română.

```
┌───────────────────────────────────────────────────────────────────────────────┐
│ TRADING-V2   Azi | Piață | Statistici | Jurnal | Setări        ⌘K  ⟳ Rulează │
├──────────────────────────────┬────────────────────────────────────────────────┤
│ ACȚIUNI SUA   72 Risk-on     │ CRYPTO   48 Neutru                             │
│ Expunere max 80% · intrări ✔ │ Expunere max 40% · intrări reduse              │
├──────────────────────────────┴────────────────────────────────────────────────┤
│ SEMNALE AZI (12)   [Toate] [Acțiuni] [Crypto]   [Confirmat] [Urmărit]           │
│ ● NVDA  VCP breakout   Scor 81  Confirmat  Istoric 61% (23)  +0.9R  ▁▃▅▇      │
│ ● SOL   Pullback trend Scor 74  Confirmat  Istoric 55% (41)  +0.6R  ▂▄▃▆      │
│ ● CRWD  Momentum burst Scor 66  Urmărit    Eșantion mic (7)         ▃▂▅▇      │
└───────────────────────────────────────────────────────────────────────────────┘
```

Pagini:
1. **Azi:** cardurile de regim, lista semnalelor (sortare, filtre, mini-grafic), ultima rulare și starea surselor.
2. **Detaliu semnal:** grafic lumânări cu intrare/stop/țintă și volum; checklist „de ce” (fiecare regulă
   îndeplinită); Time Machine (rată, R, eșantion, distribuția rezultatelor, lista cazurilor istorice);
   sentiment și știri; plan și mărime poziție; butoane „Am intrat” / „Ignor”.
3. **Piață:** componentele regimului în timp, heatmap pe sectoare, VIX și randamente obligațiuni,
   calendar economic și de earnings (faza 2).
4. **Statistici:** acuratețea reală — rată de câștig, expectanță, R cumulat, defalcare pe setup, piață și
   regim; semnale vs trade-urile mele.
5. **Jurnal:** trade-urile mele, deschise și închise.
6. **Setări:** capital, risc %, praguri, watchlist, ponderi, starea surselor de date.

## 8. Faze de livrare

Fiecare fază lasă aplicația funcțională.

- **Faza 1 — Nucleul:** provideri cu fallback și cache, univers, regim (acțiuni + crypto), 4 setup-uri,
  Time Machine, scor/status, plan, tracker, scheduler; paginile Azi, Detaliu, Statistici, Setări;
  Docker Compose.
- **Faza 2 — Context:** sentiment și știri cu veto, PEAD, pagina Piață (heatmap, macro, calendar),
  Jurnal, circuit breaker (blochează intrările după pierderi mari în jurnal).
- **Faza 3 — Extra:** deep dive `last30days` la cerere, tranzacții Congres/13F (SEC), rezumate AI
  opționale (doar cu cheia mea Claude), notificări.

## 9. Testare și calitate

- Teste `pytest` pentru fiecare detector, simulator, scor și tracker, pe date fixture salvate (fără rețea).
- Test explicit anti-look-ahead: detectorul rulat pe date trunchiate la ziua D dă același rezultat ca pe datele complete.
- Teste pentru provideri cu răspunsuri înregistrate; fallback-ul e testat simulând căderea sursei primare.
- Frontend: TypeScript strict, ESLint; teste de componentă doar pentru logica netrivială.

## 10. Decizii lăsate implementării (calls ale mele, pot fi schimbate)

- SQLite pentru semnale/rezultate/jurnal; Parquet pentru OHLCV.
- `uv` pentru Python, `npm` pentru frontend; un `Makefile` cu `make dev` / `make test`.
- Orele de rulare, pragurile setup-urilor, ponderile scorului și costurile se pot ajusta din Setări sau config.
- Monorepo: `backend/`, `frontend/`, `docs/`.
- Doar semnale **long** (cum e și proiectul sursă); short poate veni mai târziu.
- Un semnal cu intrare buy-stop neatinsă în 3 zile de tranzacționare expiră ca „neactivat”
  (nu intră în rata de câștig, dar e numărat separat).
- Crypto folosește bare zilnice 7/7; expirarea de 20 de zile se numără în bare.
- Datele de earnings: yfinance → Nasdaq earnings calendar (ca în OpenTerminal).

## 11. Riscuri

- **Surse neoficiale** (TradingView scanner, Yahoo, StockTwits) se pot schimba sau bloca → fallback,
  cache, starea surselor vizibilă în UI.
- **Survivorship bias** în istoricul pe setup (universul de azi nu include firmele delistate) → afișat ca
  avertisment; statisticile reale (tracker) sunt sursa de adevăr.
- **Limite de rată** la descărcarea inițială a 10 ani × ~1.500 simboluri → descărcare în loturi, o singură
  dată, apoi incremental.
