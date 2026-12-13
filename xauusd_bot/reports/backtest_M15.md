# XAUUSD backtest - M15
Data: 684,169 real M1 bars (Dukascopy ticks -> bid candles), 2025-01-01 23:00:00+00:00 -> 2026-12-04 21:59:00+00:00. Mean spread 0.6538. Commission $7.0/lot, slippage 0.05/fill.
Consensus: score >= 80.0, groups >= 4. Split IS/OOS at 2026-01-01.
## Full system
| period | total_trades | win_rate | profit_factor | expectancy_r | avg_rr_realised | net_r | max_consecutive_losses | net_profit | return_pct | max_drawdown_pct |
|---|---|---|---|---|---|---|---|---|---|---|
| in-sample | 209 | 0.311 | 0.918 | -0.057 | 2.034 | -11.8 | 10 | -568.4 | -5.680 | 12.4 |
| out-of-sample | 218 | 0.294 | 0.797 | -0.143 | 1.919 | -31.2 | 13 | -1408.3 | -14.1 | 19.9 |
| walk-forward OOS | 334 | 0.293 | 0.820 | -0.127 | 1.975 | -42.4 | 14 | -1878.4 | -18.8 | 22.1 |

Consensus candidates (OOS): 1324; rejected (OOS): {'risk: spread # > max #': 462, 'sl/tp: opposing liquidity at # is closer than #R': 185, 'sl/tp: no structural SL between # and #': 28, 'cooldown/duplicate': 140, 'sl/tp: structural SL too wide (> #); signal cancelled': 172, 'limit expired (not filled)': 41, 'sl/tp: volatility/spread too high: min SL # > max SL #': 38, 'risk: # consecutive losses - paused': 28, 'risk: # positions already open (max #)': 10, 'risk: spread is #% of SL (max #%)': 2}

Random-entry baseline (same costs, SL 1.5xATR, 2R): 2996 trades, win 30.9%, PF 0.891, expectancy -0.075 R

## Walk-forward folds
| period | total_trades | win_rate | profit_factor | expectancy_r | avg_rr_realised | net_r | max_consecutive_losses | net_profit | return_pct | max_drawdown_pct |
|---|---|---|---|---|---|---|---|---|---|---|
| 2025-07-01..2025-09-01 | 42 | 0.262 | 0.561 | -0.324 | 1.582 | -13.6 | 7 | -636.6 | -6.370 | 8.690 |
| 2025-09-01..2025-11-01 | 36 | 0.361 | 1.298 | 0.191 | 2.297 | 6.858 | 10 | 312.3 | 3.340 | 4.600 |
| 2025-11-01..2026-01-01 | 34 | 0.353 | 1.200 | 0.129 | 2.200 | 4.401 | 4 | 182.2 | 1.880 | 2.260 |
| 2026-01-01..2026-03-01 | 13 | 0.308 | 0.845 | -0.107 | 1.901 | -1.397 | 4 | -93.8 | -0.950 | 1.880 |
| 2026-03-01..2026-05-01 | 15 | 0.467 | 1.434 | 0.231 | 1.639 | 3.470 | 4 | 83.8 | 0.860 | 2.190 |
| 2026-05-01..2026-07-01 | 57 | 0.281 | 0.735 | -0.191 | 1.884 | -10.9 | 10 | -446.6 | -4.540 | 9.450 |
| 2026-07-01..2026-09-01 | 41 | 0.146 | 0.301 | -0.597 | 1.757 | -24.5 | 14 | -1002.2 | -10.7 | 10.7 |
| 2026-09-01..2026-11-01 | 50 | 0.280 | 0.784 | -0.155 | 2.017 | -7.766 | 10 | -300.1 | -3.570 | 6.150 |
| 2026-11-01..2027-01-01 | 46 | 0.326 | 1.031 | 0.021 | 2.130 | 0.950 | 7 | 22.6 | 0.280 | 4.550 |

## Sensitivity (OOS, IS weights)
| period | total_trades | win_rate | profit_factor | expectancy_r | avg_rr_realised | net_r | max_consecutive_losses | net_profit | return_pct | max_drawdown_pct |
|---|---|---|---|---|---|---|---|---|---|---|
| score>=70,groups>=3 | 502 | 0.299 | 0.845 | -0.109 | 1.983 | -54.6 | 25 | -2221.3 | -22.2 | 32.5 |
| score>=75,groups>=4 | 275 | 0.273 | 0.733 | -0.194 | 1.954 | -53.5 | 16 | -2329.8 | -23.3 | 27.7 |
| score>=80,groups>=4 | 218 | 0.294 | 0.797 | -0.143 | 1.919 | -31.2 | 13 | -1408.3 | -14.1 | 19.9 |
| score>=85,groups>=5 | 53 | 0.302 | 0.795 | -0.143 | 1.839 | -7.571 | 5 | -343.1 | -3.430 | 5.920 |

## Strategies standalone (market entry, structural SL, 2R target, real costs)
| strategy | group | IS trades | IS win% | IS PF | IS exp R | OOS trades | OOS win% | OOS PF | OOS exp R |
|---|---|---|---|---|---|---|---|---|---|
| VWAP | volatility | 1471 | 0.327 | 0.961 | -0.026 | 1345 | 0.359 | 1.120 | 0.077 |
| Supply and Demand | zones | 210 | 0.290 | 0.813 | -0.133 | 167 | 0.335 | 1.015 | 0.010 |
| RSI Divergence | momentum | 326 | 0.273 | 0.741 | -0.188 | 308 | 0.334 | 0.994 | -0.004 |
| MACD | momentum | 1832 | 0.311 | 0.892 | -0.074 | 1713 | 0.332 | 0.980 | -0.014 |
| Fair Value Gap | zones | 1763 | 0.293 | 0.825 | -0.124 | 1581 | 0.325 | 0.957 | -0.029 |
| Smart Money Concepts | structure | 1338 | 0.291 | 0.813 | -0.133 | 1265 | 0.327 | 0.953 | -0.032 |
| Change of Character | structure | 1116 | 0.315 | 0.907 | -0.064 | 1014 | 0.325 | 0.950 | -0.034 |
| EMA 20/50/200 | trend | 1792 | 0.358 | 1.104 | 0.067 | 1712 | 0.322 | 0.938 | -0.042 |
| ATR Volatility | volatility | 2117 | 0.307 | 0.885 | -0.080 | 1903 | 0.317 | 0.924 | -0.051 |
| Break of Structure | structure | 830 | 0.315 | 0.902 | -0.067 | 815 | 0.317 | 0.918 | -0.056 |
| Bollinger Bands | volatility | 1568 | 0.311 | 0.898 | -0.071 | 1571 | 0.313 | 0.909 | -0.063 |
| Trendline Breakout | trend | 1149 | 0.293 | 0.829 | -0.121 | 1108 | 0.312 | 0.900 | -0.069 |
| Order Block | zones | 2541 | 0.316 | 0.912 | -0.060 | 2352 | 0.308 | 0.886 | -0.079 |
| Candlestick Patterns | price_action | 2150 | 0.259 | 0.696 | -0.225 | 1994 | 0.306 | 0.876 | -0.086 |
| Breakout and Retest | price_action | 822 | 0.285 | 0.791 | -0.150 | 726 | 0.302 | 0.859 | -0.098 |
| Support and Resistance | zones | 7933 | 0.291 | 0.817 | -0.129 | 7645 | 0.298 | 0.845 | -0.109 |
| Fibonacci Retracement | zones | 654 | 0.297 | 0.835 | -0.115 | 671 | 0.300 | 0.828 | -0.120 |
| Liquidity Sweep | price_action | 1605 | 0.287 | 0.801 | -0.142 | 1506 | 0.291 | 0.818 | -0.129 |
| Multi-Timeframe Confirmation | trend | 407 | 0.307 | 0.882 | -0.082 | 394 | 0.292 | 0.815 | -0.131 |
| ICT Concepts | structure | 336 | 0.324 | 0.953 | -0.032 | 249 | 0.281 | 0.774 | -0.162 |
