# XAUUSD AI Signal Bot (Gold)

Faqat XAUUSD uchun signal + paper-trading bot: MetaTrader 5 dan real ma'lumot → 20 ta strategiya →
AI Consensus Engine → struktura asosidagi SL/TP → news filter → risk management → Telegram.
**Real hisobda avtomatik savdo ochish funksiyasi YO'Q** (dizayn bo'yicha; kodda order yuboradigan joy umuman yo'q).

> ⚠️ **Eng muhim natija — avval shuni o'qing.** Tizim 23 oylik real XAUUSD ma'lumotida (Dukascopy tick → M1,
> real spread + $7/lot komissiya + slippage) to'liq tekshirildi. Dastur texnik jihatdan ishlaydi, lekin
> **hozirgi 20 strategiya va consensus sozlamalari xarajatlardan keyin foydali emas**: walk-forward
> out-of-sample natija M15 da PF 0.82 / −0.13R/savdo, M5 da PF 0.83 / −0.12R/savdo, bu tasodifiy
> kirishdan (−0.075R) ham yaxshi emas. Pastdagi [Backtest natijalari](#9-backtest-natijalari-real-malumot)
> bo'limiga qarang. Shuning uchun bot faqat **signal/paper** rejimida, va har bir signal xabarida
> tizimning haqiqiy tarixiy statistikasi ("⚠️ ustunlik tasdiqlanmagan") ko'rsatiladi.

---

## 1. Arxitektura

```
xauusd_bot/
├── app/
│   ├── config.py               # .env sozlamalari (pydantic-settings)
│   ├── main.py                 # bot + scheduler + admin panel (bitta jarayon)
│   ├── core/
│   │   ├── bars.py             # OHLC + kesh indikatorlar, faqat YOPILGAN shamlar, look-ahead himoyasi
│   │   ├── indicators.py       # EMA, RSI, ATR, MACD, Bollinger, VWAP, pivotlar (kauzal)
│   │   ├── structure.py        # swing, BOS / CHoCH, likvidlik darajalari
│   │   ├── context.py          # MarketContext: strategiya ko'radigan yagona ma'lumot
│   │   └── models.py           # StrategyResult, TradePlan, ConsensusResult
│   ├── data/
│   │   ├── mt5_provider.py     # MetaTrader5 (read-only), avtomatik qayta ulanish + backoff
│   │   ├── bridge_provider.py  # Linux/Docker uchun: Windows'dagi MT5 bridge orqali
│   │   ├── csv_provider.py     # tarixiy REPLAY (faqat dev; foydalanuvchiga yuborilmaydi)
│   │   ├── market_data.py      # barcha TF, eskirgan narx / yopilmagan sham filtri
│   │   └── history.py          # tarixiy M1 yuklash, TF larga resample
│   ├── strategies/             # 20 strategiya — har biri alohida faylda (s01 … s20)
│   ├── engine/
│   │   ├── consensus.py        # AI Consensus Engine (mustaqil guruhlar, vaznlar, NO TRADE)
│   │   ├── sl_tp.py            # Entry / SL / TP1-3 rejalashtiruvchi
│   │   ├── risk.py             # risk %, kunlik limit, ketma-ket zarar, lot hisobi
│   │   ├── news_filter.py      # iqtisodiy kalendar (CPI, NFP, FOMC, PCE, Claims, Powell…)
│   │   ├── trade_sim.py        # TP/SL simulyatsiyasi (backtest va paper tracker uchun bir xil)
│   │   ├── stats.py            # strategiya tarixiy statistikasi → vazn (shrinkage bilan)
│   │   └── signal_service.py   # jonli pipeline + paper tracker
│   ├── backtest/               # engine, metrics, run (IS/OOS/walk-forward), ablation
│   ├── db/                     # SQLAlchemy async (PostgreSQL / SQLite)
│   ├── bot/                    # aiogram 3: menyu, handlerlar, formatlash
│   └── admin/                  # FastAPI admin panel + dashboard
├── mt5_bridge/server.py        # Windows'da MT5 yonida ishlaydigan read-only HTTP bridge
├── scripts/build_m1_from_ticks.py  # tick → M1 (real spread bilan)
├── tests/                      # 42 ta test (real ma'lumot, e2e, bot, admin)
├── reports/                    # backtest hisobotlari (md + json)
├── Dockerfile, docker-compose.yml, .env.example
```

### Ma'lumot oqimi (har yangi yopilgan M15/M5 shamda)

1. `MarketDataService` — MT5 dan tick va 7 ta TF (M1, M5, M15, M30, H1, H4, D1). Oxirgi tick
   `MAX_DATA_AGE_SECONDS` dan eski bo'lsa (bozor yopiq / ulanish yo'q) → **tahlil yo'q**.
   Hali yopilmagan sham har bir TF dan olib tashlanadi.
2. 20 strategiya faqat `MarketContext` ni o'qiydi. Ma'lumot yetmasa → `INVALID` (taxmin qilinmaydi);
   valid strategiyalar 75% dan kam bo'lsa → NO TRADE.
3. Consensus → SL/TP planner → news filter → risk manager → dublikat tekshiruvi → DB → Telegram.
4. Har 30 soniyada tracker barcha PENDING/OPEN signallarni M1 shamlar bo'yicha kuzatadi: limit to'ldimi,
   TP1/TP2/TP3/SL/BE, va foydalanuvchilarga xabar beradi.

## 2. 20 strategiya va mustaqil guruhlar

| # | Strategiya | Fayl | Guruh |
|---|---|---|---|
| 1 | Smart Money Concepts (discount/premium) | s01_smart_money.py | structure |
| 2 | ICT (Asian range raid + kill zone + displacement) | s02_ict.py | structure |
| 3 | Order Block | s03_order_block.py | zones |
| 4 | Fair Value Gap | s04_fvg.py | zones |
| 5 | Break of Structure | s05_bos.py | structure |
| 6 | Change of Character | s06_choch.py | structure |
| 7 | Liquidity Sweep | s07_liquidity_sweep.py | price_action |
| 8 | Support & Resistance (M15 + H1 ko'p tegishli darajalar) | s08_support_resistance.py | zones |
| 9 | Supply & Demand (base → impulse, fresh zone) | s09_supply_demand.py | zones |
| 10 | EMA 20/50/200 | s10_ema.py | trend |
| 11 | RSI Divergence (regular + hidden) | s11_rsi_divergence.py | momentum |
| 12 | MACD | s12_macd.py | momentum |
| 13 | Fibonacci (OTE 0.618–0.786) | s13_fibonacci.py | zones |
| 14 | VWAP (sessiya) | s14_vwap.py | volatility |
| 15 | Bollinger (squeeze breakout / re-entry) | s15_bollinger.py | volatility |
| 16 | ATR Volatility (rejim + displacement) | s16_atr_volatility.py | volatility |
| 17 | Trendline Breakout | s17_trendline_breakout.py | trend |
| 18 | Breakout & Retest | s18_breakout_retest.py | price_action |
| 19 | Candlestick Patterns (engulfing, pin bar, star) | s19_candlestick.py | price_action |
| 20 | Multi-Timeframe (H4/H1/M30/M15) | s20_mtf_confirmation.py | trend |

Har biri qaytaradi: `BUY/SELL/NEUTRAL`, strength 0–1, entry + entry zone, SL tavsiyasi, TP tavsiyasi,
izoh, va (engine tomonidan) backtestdan olingan ishonchlilik statistikasi.

## 3. Consensus Engine

* O'zaro bog'liq strategiyalar bitta guruhda: **trend, momentum, structure, zones, volatility, price_action**.
  Guruh ichida vaznli ovoz hisoblanadi va guruh **bitta mustaqil tasdiq** sifatida sanaladi
  (masalan, 4 ta struktura strategiyasi = 1 ta guruh).
* Guruh ichida |net| / jami < 0.6 bo'lsa guruh "ziddiyatli" → hisoblanmaydi.
* Vazn = backtest expectancy asosida, kichik namunada neytralga **shrink** qilinadi
  (10 ta omadli savdo 1000 ta savdoli strategiyadan ustun bo'lolmaydi).
* Score (0–100) = breadth 30 + agreement 30 + strength 20 + H1/H4 trend 10 + reliability 10.
  **Bu foyda ehtimoli emas** — haqiqiy ishonchlilik alohida, walk-forward statistikada.
* SIGNAL sharti: ≥4 guruh, score ≥80, qarama-qarshi dalil ≤35%, qarama-qarshi guruh ≤1,
  H1 va H4 ikkalasi qarshi bo'lmasin, R:R ≥ 1:2, spread ≤ limit, news oynasi tashqarisida.

## 4. Entry / Stop Loss / Take Profit

* **SL nomzodlari:** tasdiqlangan swing low/high (k=2,3,5), oxirgi 3 sham sweep ekstremumi,
  rozi bo'lgan strategiyalar SL lari. Har biriga `0.10×ATR` bufer, SELL da spread qo'shiladi
  (sell stop ASK da uriladi).
* **Eng yaqin (kichik) struktur SL** tanlanadi, lekin:
  `min = max(0.6×ATR, $1.5, 4×spread)` (shovqin), `max = min(2.5×ATR, $15)` — kattaroq bo'lsa **signal bekor**.
* **Entry:** narx entry-zonadan chiqib ketgan bo'lsa LIMIT (zona chetida, 4 sham amal qiladi), aks holda MARKET.
* **TP1 = 2R, TP2 = 3R, TP3 = 4.5R** (komissiya+slippage hisobga olingan R). TP1 da 50% yopiladi va SL
  breakeven(+xarajat)ga ko'chadi, TP2 da 30%, TP3 da qolgani.
* Yo'lda 1R dan yaqin qarama-qarshi likvidlik (untaken swing H1/M15) bo'lsa → signal yo'q.

## 5. Risk management (admin paneldan o'zgaradi)

| Parametr | Default |
|---|---|
| Risk / savdo | 0.5% (0.25–0.5 oralig'ida qisiladi) |
| Kunlik max zarar | 1.5% |
| Ketma-ket zarar | 3 → shu kun uchun pauza |
| Bir vaqtda ochiq | 2 |
| Min R:R | 1:2 (pastga tushirib bo'lmaydi) |
| Max spread | $0.60, va spread ≤ 15% SL |
| Lot | `balance × risk% / ((SL + komissiya + slippage) × 100)`, 0.01 ga pastga yaxlitlanadi |

## 6. O'rnatish va ishga tushirish

### 6.1. Variant A — hammasi Windows'da (eng oddiy)

1. MetaTrader 5 ni o'rnating, **demo** hisobga kiring, `Market Watch` da XAUUSD ko'rinsin.
   `Tools → Options → Expert Advisors → Allow algorithmic trading` (Python API uchun).
2. Python 3.12+:
   ```bat
   cd xauusd_bot
   python -m venv .venv && .venv\Scripts\activate
   pip install -r requirements-windows-mt5.txt
   copy .env.example .env
   ```
3. `.env`: `DATA_PROVIDER=mt5`, `MT5_LOGIN/PASSWORD/SERVER`, `MT5_SYMBOL` (brokerdagi nom: XAUUSD,
   XAUUSDm, GOLD…), `TELEGRAM_BOT_TOKEN`, `ADMIN_IDS`, `ADMIN_PASSWORD`,
   `DATABASE_URL=sqlite+aiosqlite:///./data/bot.db` (yoki PostgreSQL).
4. Ishga tushirish: `python -m app.main`
   Admin panel: `http://localhost:8000` (login `.env` dagi ADMIN_USERNAME/ADMIN_PASSWORD).

### 6.2. Variant B — bot Docker/Linux'da, MT5 Windows'da (bridge)

`MetaTrader5` Python paketi faqat Windows'da ishlaydi. Shuning uchun:

1. **Windows** (MT5 bilan bir kompyuter):
   ```bat
   pip install -r requirements-windows-mt5.txt
   set BRIDGE_TOKEN=uzun-tasodifiy-token
   python mt5_bridge\server.py        :: 0.0.0.0:8765, faqat o'qish (order endpoint yo'q)
   ```
2. **Linux server**:
   ```bash
   cp .env.example .env        # DATA_PROVIDER=mt5_bridge, MT5_BRIDGE_URL=http://<windows-ip>:8765, MT5_BRIDGE_TOKEN=...
   cp data/manual_news.example.json data/manual_news.json
   docker compose up -d --build   # PostgreSQL + bot + admin (:8000)
   docker compose logs -f bot
   docker compose exec bot tail -f logs/bot.log
   ```
   Bridge portini faqat ichki tarmoq/VPN orqali oching.

### 6.3. Telegram

1. @BotFather → `/newbot` → token → `.env` `TELEGRAM_BOT_TOKEN`.
2. O'z ID ingizni `ADMIN_IDS` ga yozing. Admin buyruqlari: `/grant <tg_id> <kun>` (premium; 0 = bekor),
   `/bot on|off`, `/status`.
3. Menyu: 📊 XAUUSD Analysis · 🟢 BUY Signals · 🔴 SELL Signals · 📈 Market Trend · 🧠 AI Analysis ·
   📉 Live Market Data · 📋 Signal History · 📊 Performance Statistics · ⚙️ Settings · 👑 Premium.
4. `SIGNALS_FREE_FOR_ALL=false` qilsangiz signallar faqat premium foydalanuvchilarga ketadi.
   To'lov tizimi integratsiyasi yo'q — premium admin tomonidan beriladi.

### 6.4. News filter

* Default manba: ForexFactory haftalik JSON (`NEWS_CALENDAR_URL`), har soatda yangilanadi.
* Qo'lda qo'shish: `data/manual_news.json` (format `manual_news.example.json` dagi kabi:
  `[{"title": "FOMC Statement", "country": "USD", "date": "2026-12-16T19:00:00Z", "impact": "High"}]`).
* `NEWS_FAIL_CLOSED=true` — kalendar yuklanmasa yangi signal berilmaydi (xavfsizroq).

## 7. Backtest

```bash
# 1) Real tarixiy ma'lumot: Dukascopy tick datasetlari (MIT litsenziya)
git clone --depth 1 https://github.com/Touhid-HZ/xauusd-tick-data-2025
git clone --depth 1 https://github.com/Touhid-HZ/xauusd-tick-data-2026
python scripts/build_m1_from_ticks.py --out data/XAUUSD_M1.csv.gz xauusd-tick-data-2025/data xauusd-tick-data-2026/data

# 2) To'liq hisobot: strategiyalar taqqoslash, IS/OOS, walk-forward, sezgirlik, random baseline
python -m app.backtest.run --tf M15            # -> reports/backtest_M15.md/json + data/strategy_stats.json
python -m app.backtest.run --tf M5 --save-stats data/strategy_stats_M5.json

# 3) Oldindan belgilangan robustlik variantlari
python -m app.backtest.ablation --tf M15       # -> reports/ablation_M15.md
```

O'z brokeringiz ma'lumoti bilan: MT5 dan M1 tarixni `time,open,high,low,close,tick_volume,spread`
(spread $ da) CSV ga eksport qilib, `--data` bilan bering.

**Look-ahead va overfitting himoyasi:**
* Har qaror nuqtasida har bir TF dan faqat o'sha vaqtda **yopilgan** shamlar ko'rinadi
  (`Bars.closed_count`); swing nuqta faqat `k` sham keyin tasdiqlangach ko'rinadi.
  Test: kelajak ma'lumotini kesib tashlash natijani o'zgartirmaydi (`test_no_look_ahead…`).
* Kirish keyingi M1 sham ochilishida (ASK/BID), SL/TP M1 bo'yicha, bitta shamda SL va TP — **SL birinchi**.
* Real minutlik spread, $7/lot komissiya, 0.05 slippage har fill.
* Strategiya parametrlari oldindan belgilangan, test ma'lumotida optimizatsiya qilinmaydi; yagona
  "o'rganiladigan" narsa — trening oynasidan olingan shrink qilingan vaznlar.
* Walk-forward: 6 oy trening → 2 oy test, siljuvchi oyna; har test faqat o'zidan oldingi ma'lumot vaznlari bilan.

## 8. Testlar

```bash
pip install -r requirements-dev.txt
python -m pytest -q          # 42 passed
```

Nima tekshiriladi: indikatorlar kauzalligi, yopilmagan sham chiqarib tashlanishi, look-ahead yo'qligi
(real ma'lumotda), 20 strategiya real 3 oylik ma'lumotda xatosiz va har biri ovoz beradi, ma'lumot
yetmasa INVALID, consensus (bog'liq strategiyalar = 1 guruh, ziddiyat → NO TRADE, HTF blok),
SL struktura ortida / min-max / SELL spread, lot hisobi va barcha risk limitlari, TP1→BE simulyatsiyasi,
SL-first qoidasi, news parsing va oyna, MT5 provider (soxta MT5 moduli bilan: server vaqti → UTC,
qayta ulanish, xato), bridge (mock HTTP), **end-to-end**: real tarixiy narx → signal → DB → dublikat yo'q →
tracker natijani aniqlaydi → Telegram handlerlar (barcha 10 tugma + /start) → admin API.

## 9. Backtest natijalari (real ma'lumot)

Ma'lumot: 684 169 ta real M1 sham, 2025-01-01 → 2026-12-04 (Dukascopy). O'rtacha spread $0.65.
IS = 2025, OOS = 2026 (IS vaznlari bilan). Default sozlamalar (score ≥80, ≥4 guruh).

| | Savdolar | Win rate | PF | Expectancy | Max DD | Max ketma-ket zarar |
|---|---|---|---|---|---|---|
| M15 in-sample | 209 | 31.1% | 0.92 | −0.06R | 12.4% | 10 |
| M15 out-of-sample | 218 | 29.4% | 0.80 | −0.14R | 19.9% | 13 |
| **M15 walk-forward OOS** | 334 | 29.3% | **0.82** | **−0.13R** | 22.1% | 14 |
| M5 in-sample | 120 | 23.3% | 0.58 | −0.33R | 19.2% | 12 |
| M5 out-of-sample | 278 | 29.5% | 0.89 | −0.08R | 15.2% | 15 |
| **M5 walk-forward OOS** | 380 | 28.2% | **0.83** | **−0.12R** | 25.6% | 17 |
| Tasodifiy kirish (M15, xuddi shu xarajatlar) | 2996 | 30.9% | 0.89 | −0.075R | | |

Robustlik variantlari (M15 walk-forward, `reports/ablation_M15.md`): HTF-only, London+NY sessiya,
ikkalasi birga, min SL 1.0×ATR, max spread 0.80, hammasi birga — **barchasi manfiy**
(−0.08R … −0.13R). Eng yaxshisi (HTF + sessiya) 9 dan 6 foldda musbat, lekin umumiy −0.10R.
Alohida strategiyalar (2R target, real xarajat): 2026 yilda faqat VWAP (+0.08R) va Supply/Demand (+0.01R)
nolga yaqin musbat, qolganlari manfiy — to'liq jadval `reports/backtest_M15.md`.

**Xulosa:** dastur (ma'lumot, strategiyalar, consensus, risk, bot, admin, tracker) ishlaydi va
tekshirilgan; ammo bu strategiyalar to'plami XAUUSD da xarajatdan keyin **foyda ustunligini ko'rsatmadi**.
Real pul bilan ishlatmang. Keyingi qadamlar: (1) o'z brokeringizning (pastroq spread) MT5 tarixida
qayta backtest, (2) kamida 1–3 oy demo/paper forward test, (3) yangi strategiya g'oyalarini faqat
walk-forward OOS da musbat bo'lsa qo'shish.

## 10. Tekshirilmagan / cheklovlar (ochiq aytilgan)

* **Haqiqiy MT5 terminali bilan ishga tushirilmadi** — bu muhit Linux, MT5 yo'q. MT5 provider
  `MetaTrader5` API ga mos soxta modul bilan test qilindi. Birinchi ishga tushirishda `logs/bot.log`
  da `MT5 connected` va admin paneldagi narxni broker terminalidagi narx bilan solishtiring.
* **Telegram API ga real ulanish sinalmadi** (token yo'q); handlerlar aiogram Dispatcher orqali
  mock transport bilan to'liq sinaldi.
* **ForexFactory kalendariga ulanish bu muhitda bloklangan** — parser haqiqiy format namunasi bilan
  test qilindi; fail-closed rejimi ishlashi tekshirildi. Backtestda tarixiy yangiliklar filtri **yo'q**
  (tarixiy kalendar manbai mavjud emas edi).
* Backtest ma'lumoti Dukascopy narxlari; brokeringiz narxi/spreadi biroz farq qiladi.
* Unit/e2e testlar SQLite da; Docker image yig'ildi va `docker compose` (PostgreSQL 16 + bot + admin) REPLAY rejimida ishga tushirib tekshirildi: tahlil sikli ishladi, admin API javob berdi, sozlama PostgreSQL ga yozildi.
* Redis kerak bo'lmadi (dublikat nazorati DB dagi unique `dedup_key` orqali).
* TA-Lib/pandas-ta o'rniga indikatorlar numpy/pandas da yozilgan (standart Wilder formulalari,
  kauzallik testlari bilan) — binar bog'liqlik muammolarisiz.
