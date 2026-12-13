# XAUUSD backtest - M5
Data: 684,169 real M1 bars (Dukascopy ticks -> bid candles), 2025-01-01 23:00:00+00:00 -> 2026-12-04 21:59:00+00:00. Mean spread 0.6538. Commission $7.0/lot, slippage 0.05/fill.
Consensus: score >= 80.0, groups >= 4. Split IS/OOS at 2026-01-01.
## Full system
| period | total_trades | win_rate | profit_factor | expectancy_r | avg_rr_realised | net_r | max_consecutive_losses | net_profit | return_pct | max_drawdown_pct |
|---|---|---|---|---|---|---|---|---|---|---|
| in-sample | 120 | 0.233 | 0.576 | -0.325 | 1.891 | -39.0 | 12 | -1735.8 | -17.4 | 19.2 |
| out-of-sample | 278 | 0.295 | 0.891 | -0.077 | 2.129 | -21.5 | 15 | -938.6 | -9.390 | 15.2 |
| walk-forward OOS | 380 | 0.282 | 0.827 | -0.124 | 2.110 | -47.2 | 17 | -2148.7 | -21.5 | 25.6 |

Consensus candidates (OOS): 2383; rejected (OOS): {'sl/tp: opposing liquidity at # is closer than #R': 529, 'risk: spread # > max #': 937, 'risk: spread is #% of SL (max #%)': 163, 'sl/tp: structural SL too wide (> #); signal cancelled': 113, 'limit expired (not filled)': 76, 'cooldown/duplicate': 152, 'risk: # consecutive losses - paused': 87, 'sl/tp: no structural SL between # and #': 16, 'sl/tp: volatility/spread too high: min SL # > max SL #': 27, 'risk: daily loss limit #% reached': 2, 'risk: # positions already open (max #)': 2}

Random-entry baseline (same costs, SL 1.5xATR, 2R): 3000 trades, win 29.1%, PF 0.821, expectancy -0.127 R

## Walk-forward folds
| period | total_trades | win_rate | profit_factor | expectancy_r | avg_rr_realised | net_r | max_consecutive_losses | net_profit | return_pct | max_drawdown_pct |
|---|---|---|---|---|---|---|---|---|---|---|
| 2025-07-01..2025-09-01 | 22 | 0.273 | 0.661 | -0.246 | 1.763 | -5.422 | 5 | -278.8 | -2.790 | 2.960 |
| 2025-09-01..2025-11-01 | 29 | 0.207 | 0.534 | -0.369 | 2.048 | -10.7 | 6 | -479.2 | -4.930 | 4.930 |
| 2025-11-01..2026-01-01 | 23 | 0.217 | 0.630 | -0.290 | 2.268 | -6.662 | 8 | -274.2 | -2.970 | 4.260 |
| 2026-01-01..2026-03-01 | 20 | 0.150 | 0.284 | -0.609 | 1.608 | -12.2 | 12 | -497.1 | -5.540 | 5.970 |
| 2026-03-01..2026-05-01 | 20 | 0.300 | 1.202 | 0.141 | 2.805 | 2.831 | 6 | 57.7 | 0.680 | 2.990 |
| 2026-05-01..2026-07-01 | 77 | 0.364 | 1.158 | 0.101 | 2.027 | 7.757 | 7 | 278.1 | 3.260 | 4.610 |
| 2026-07-01..2026-09-01 | 44 | 0.295 | 0.856 | -0.101 | 2.042 | -4.458 | 8 | -178.3 | -2.020 | 5.270 |
| 2026-09-01..2026-11-01 | 59 | 0.186 | 0.550 | -0.366 | 2.400 | -21.6 | 12 | -855.6 | -9.920 | 12.5 |
| 2026-11-01..2027-01-01 | 86 | 0.337 | 1.056 | 0.037 | 2.076 | 3.206 | 9 | 78.8 | 1.010 | 4.680 |

## Sensitivity (OOS, IS weights)
| period | total_trades | win_rate | profit_factor | expectancy_r | avg_rr_realised | net_r | max_consecutive_losses | net_profit | return_pct | max_drawdown_pct |
|---|---|---|---|---|---|---|---|---|---|---|
| score>=70,groups>=3 | 747 | 0.298 | 0.896 | -0.073 | 2.105 | -54.6 | 21 | -2483.4 | -24.8 | 28.7 |
| score>=75,groups>=4 | 378 | 0.283 | 0.854 | -0.104 | 2.163 | -39.5 | 20 | -1818.3 | -18.2 | 22.4 |
| score>=80,groups>=4 | 278 | 0.295 | 0.891 | -0.077 | 2.129 | -21.5 | 15 | -938.6 | -9.390 | 15.2 |
| score>=85,groups>=5 | 60 | 0.250 | 0.653 | -0.261 | 1.958 | -15.6 | 10 | -719.5 | -7.200 | 9.850 |

## Strategies standalone (market entry, structural SL, 2R target, real costs)
| strategy | group | IS trades | IS win% | IS PF | IS exp R | OOS trades | OOS win% | OOS PF | OOS exp R |
|---|---|---|---|---|---|---|---|---|---|
| VWAP | volatility | 2374 | 0.276 | 0.760 | -0.174 | 1957 | 0.311 | 0.903 | -0.067 |
| ICT Concepts | structure | 776 | 0.282 | 0.789 | -0.152 | 665 | 0.301 | 0.857 | -0.100 |
| Change of Character | structure | 3373 | 0.291 | 0.820 | -0.127 | 3177 | 0.300 | 0.856 | -0.101 |
| ATR Volatility | volatility | 5466 | 0.273 | 0.752 | -0.180 | 5254 | 0.297 | 0.846 | -0.108 |
| EMA 20/50/200 | trend | 5416 | 0.292 | 0.825 | -0.123 | 5122 | 0.297 | 0.843 | -0.110 |
| MACD | momentum | 5556 | 0.292 | 0.825 | -0.124 | 5161 | 0.296 | 0.837 | -0.115 |
| Bollinger Bands | volatility | 4563 | 0.269 | 0.735 | -0.194 | 4282 | 0.295 | 0.836 | -0.115 |
| Trendline Breakout | trend | 3452 | 0.282 | 0.781 | -0.157 | 3329 | 0.293 | 0.826 | -0.123 |
| Multi-Timeframe Confirmation | trend | 418 | 0.249 | 0.663 | -0.253 | 396 | 0.293 | 0.819 | -0.128 |
| Liquidity Sweep | price_action | 4809 | 0.255 | 0.685 | -0.234 | 4556 | 0.290 | 0.818 | -0.129 |
| Order Block | zones | 7807 | 0.266 | 0.722 | -0.204 | 7298 | 0.289 | 0.812 | -0.134 |
| Break of Structure | structure | 2670 | 0.295 | 0.837 | -0.115 | 2565 | 0.286 | 0.804 | -0.140 |
| Breakout and Retest | price_action | 2576 | 0.283 | 0.788 | -0.152 | 2335 | 0.286 | 0.799 | -0.144 |
| Smart Money Concepts | structure | 4188 | 0.269 | 0.730 | -0.197 | 3952 | 0.285 | 0.793 | -0.148 |
| Fair Value Gap | zones | 5259 | 0.258 | 0.693 | -0.228 | 5099 | 0.284 | 0.792 | -0.149 |
| Fibonacci Retracement | zones | 2029 | 0.275 | 0.757 | -0.176 | 1977 | 0.284 | 0.791 | -0.150 |
| Supply and Demand | zones | 598 | 0.241 | 0.630 | -0.280 | 576 | 0.281 | 0.781 | -0.157 |
| RSI Divergence | momentum | 945 | 0.270 | 0.736 | -0.193 | 830 | 0.281 | 0.777 | -0.160 |
| Support and Resistance | zones | 24060 | 0.247 | 0.656 | -0.259 | 22590 | 0.277 | 0.766 | -0.169 |
| Candlestick Patterns | price_action | 6769 | 0.252 | 0.672 | -0.245 | 6283 | 0.271 | 0.742 | -0.188 |
