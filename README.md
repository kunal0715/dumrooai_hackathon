# 5-factor trading decision system (NSE, long only)

## Setup
    pip install -r requirements.txt

Put one Screener.in export per company in `fundamentals/` (for example `TCS.xlsx`).
`prices.csv` is downloaded on the first run if it is missing.

## Run
    python trading_system.py           # build period and factor test
    python trading_system.py --final   # unseen period, run once

Outputs are written to `results/`.

Company figures come from Screener.in exports; prices come from Yahoo Finance.
Results are in `BACKTEST_REPORT.md`, design and AI log in `Proposal.pdf`.
All results use simulated money on historical data.
