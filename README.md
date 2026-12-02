# TRADING-V2

Aplicație personală de **semnale swing** (ținere zile–săptămâni) pentru **acțiuni din SUA** și **crypto**,
doar pe **date gratuite**. În fiecare zi după închiderea pieței:

1. evaluează **regimul pieței** (acțiuni și crypto): scor 0–100, expunere maximă, dacă sunt permise intrări noi;
2. caută 4 setup-uri: **VCP**, **momentum burst**, **pullback în trend**, **breakout la maximul pe 52 de săptămâni**;
3. atașează fiecărui semnal **probabilitatea istorică** („Time Machine”: toate aparițiile din ultimii 10 ani + 10.000 de simulări Monte Carlo);
4. calculează **planul de trade**: intrare, stop, ținte 2R/3R, mărimea poziției după capitalul și riscul tău;
5. **urmărește automat** fiecare semnal până la rezultat — pagina *Statistici* arată acuratețea reală.

> ⚠️ Nu este consultanță financiară și nu plasează ordine. Rezultatele istorice nu garantează rezultate viitoare.
> Decizia de a intra într-un trade îți aparține.

## Pornire rapidă

### Cu Docker (recomandat)

```bash
docker compose up -d --build
```

Deschide <http://localhost:8000>. Datele (istoric de prețuri, semnale, setări) se păstrează în folderul `data/`.

### Fără Docker

Ai nevoie de [uv](https://docs.astral.sh/uv/) și Node 22.

```bash
cd frontend && npm install && npm run build && cd ..
cd backend && uv sync
uv run uvicorn app.api:create_app --factory --port 8000
```

Pentru dezvoltare: `make dev` (backend cu reload pe :8000 + frontend Vite pe :5173).

### Date demo (fără internet)

```bash
make demo
```

Generează semnale **fictive** cu motorul real, pe prețuri sintetice. Interfața afișează banda „DATE DEMO”.

## Prima rulare

La prima pornire, aplicația descarcă **10 ani de istoric** pentru ~1.800 de acțiuni și 100 de monede.
Durează de la câteva minute la o oră, în funcție de limitele surselor gratuite. Rulările următoare sunt
incrementale. Poți porni manual o rulare din butonul **Rulează acum**.

Rulări automate (cât timp aplicația e pornită):
- **Acțiuni:** luni–vineri, 16:20 ora New York (~23:20 ora României), doar în zilele de bursă;
- **Crypto:** zilnic la 00:15 UTC;
- la pornire, dacă ultima rulare e mai veche decât ultima ședință închisă, rulează imediat.

## Cum citești un semnal

| Status | Înseamnă |
|---|---|
| **Confirmat** | scor ≥ 70, regimul permite intrări, istoric pozitiv pe un eșantion suficient |
| **Urmărit** | scor 50–69, sau regim cu intrări reduse, sau eșantion istoric prea mic |
| **Nu cumpăra** | regimul nu permite intrări sau istoricul setup-ului e negativ |

- **Istoric**: rata de câștig din aparițiile trecute ale setup-ului (pe simbol dacă are ≥ 10 cazuri, altfel pe tot universul, ≥ 30 de cazuri).
- **Expectanță**: câștigul mediu per trade, în multipli de risc (R). +0,5R = în medie câștigi jumătate din cât riști.
- Simularea include costuri (0,1% acțiuni, 0,2% crypto), ieșire la stop, la ținta de 2R sau după 20 de zile; dacă stopul și ținta sunt atinse în aceeași zi, se consideră stop.
- Istoricul pe univers e ușor optimist (lista de azi nu conține firmele delistate). **Sursa de adevăr este pagina Statistici.**

## Surse de date (gratuite, neoficiale)

| Date | Sursă principală | Rezervă |
|---|---|---|
| Lumânări acțiuni | Yahoo Finance | Stooq |
| Lumânări crypto | Binance | oglinda Binance (data-api.binance.vision) → Yahoo |
| Lista de acțiuni | TradingView scanner | listă salvată în `backend/app/data/us_static_universe.csv` |
| Lista crypto | CoinGecko (top 100, fără stablecoins) | simbolurile deja descărcate |
| Breadth / uptrend ratio | CSV-uri publice TraderMonty | — (componenta lipsește, scade încrederea) |
| VIX | FRED | — |
| Dominanță BTC | CoinGecko | — (se acumulează zilnic) |
| Funding | Binance Futures | OKX |

Sursele sunt neoficiale și se pot schimba sau bloca. Starea fiecăreia apare în *Setări → Surse de date*.
Dacă o componentă a regimului lipsește, scorul se calculează din celelalte, iar încrederea scade
(cu încredere scăzută, intrările sunt cel mult „reduse”).

## Configurare

- Capital, risc pe trade și watchlist-uri: pagina **Setări**.
- Toate pragurile (setup-uri, ponderi scor, costuri, programări): `backend/app/defaults.yaml`.
- Variabile de mediu: `TV2_DATA_DIR` (folderul de date), `TV2_STATIC_DIR` (frontend construit),
  `TV2_UNIVERSE_LIMIT` (limitează universul, util pentru teste), `TV2_DEMO=1` (banda demo).

## Teste

```bash
make test
```

## Structură

```
backend/   FastAPI, motorul de semnale (providers, store, engine, db, scheduler, api)
frontend/  React + TypeScript + Tailwind, grafice lightweight-charts și Recharts
docs/      design și plan de implementare
```

Atribuiri pentru proiectele open-source folosite: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
