# Walk-forward robustness variants (M15)

Random-entry baseline (random side, SL 1.5xATR, 2R, same costs): 2996 trades, win 30.9%, PF 0.891, exp -0.075 R

| period | total_trades | win_rate | profit_factor | expectancy_r | avg_rr_realised | net_r | max_consecutive_losses | net_profit | return_pct | max_drawdown_pct |
|---|---|---|---|---|---|---|---|---|---|---|
| A baseline (defaults) | 334 | 0.293 | 0.820 | -0.127 | 1.975 | -42.4 | 14 | -1878.4 | -18.8 | 22.1 |
| B HTF-aligned only | 306 | 0.297 | 0.839 | -0.113 | 1.982 | -34.7 | 12 | -1578.2 | -15.8 | 19.3 |
| C London+NY session 07-17 UTC | 243 | 0.292 | 0.819 | -0.128 | 1.984 | -31.2 | 11 | -1385.4 | -13.8 | 20.7 |
| D = B + C | 219 | 0.301 | 0.853 | -0.103 | 1.977 | -22.5 | 10 | -1077.2 | -10.8 | 17.2 |
| E min SL 1.0xATR | 293 | 0.304 | 0.880 | -0.084 | 2.016 | -24.6 | 18 | -1134.4 | -11.3 | 19.8 |
| F max spread 0.80 | 580 | 0.297 | 0.838 | -0.114 | 1.987 | -66.2 | 18 | -2766.0 | -27.7 | 30.6 |
| G = B + C + E + F | 267 | 0.300 | 0.832 | -0.117 | 1.945 | -31.4 | 12 | -1421.9 | -14.2 | 25.1 |

| variant | positive folds |
|---|---|
| A baseline (defaults) | 4/9 |
| B HTF-aligned only | 4/9 |
| C London+NY session 07-17 UTC | 5/9 |
| D = B + C | 6/9 |
| E min SL 1.0xATR | 4/9 |
| F max spread 0.80 | 2/9 |
| G = B + C + E + F | 2/9 |
