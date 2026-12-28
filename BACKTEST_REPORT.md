# Backtest report

Simulated capital Rs 10,00,000. Cost 0.2% per side. Target 2% a month.

| Measure | Build 2022-24 | Unseen 2025 to 24 Dec 2026 |
|---|---|---|
| Return | 40.58% | -9.50% |
| Largest drawdown | -9.06% | -10.19% |
| Trades | 22 | 9 |
| Win rate | 45.5% | 0% |
| Months hitting the 2% target | 25% | 0% |
| Buy and hold, all 15 | 46.49% (drawdown -17.85%) | -2.40% (drawdown -15.95%) |

## Profit by year

| Year | Profit (Rs) | Return on year's opening value |
|---|---|---|
| 2022 | 9,494 | 0.95% |
| 2023 | 2,19,447 | 21.74% |
| 2024 | 1,76,897 | 14.39% |
| 2025 | -95,037 | -9.50% |
| 2026 | 0 (trading stopped) | 0% |

## Factor test (build period only)

| Run | Return | Drawdown | Trades | Win rate |
|---|---|---|---|---|
| All five | 40.58% | -9.06% | 22 | 45.5% |
| Without quality | 27.62% | -6.61% | 8 | 87.5% |
| Without growth | 44.03% | -9.43% | 14 | 57.1% |
| Without value | 23.01% | -9.02% | 16 | 50.0% |
| Without trend | 32.00% | -8.15% | 12 | 75.0% |
| Without red flags | 40.58% | -9.06% | 22 | 45.5% |

The buy threshold stays at +3 when a factor is removed. No red-flag events were
supplied, so that factor had no effect.

## Why the unseen test lost

All 9 trades opened between 2 January and 1 February 2025 and closed by
28 February. Six hit the stop loss and three were closed by the drawdown limit.
Eight were in pharma or IT. The system could rebuy a stock the day it was
stopped out. These observations were not used to change the rules.
