"""5-factor trading decision system for 15 NSE stocks (long only).

python trading_system.py          build period 2022-2024 + factor test
python trading_system.py --final  unseen period 2025-2026 (run once, at the end)
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SECTORS = [["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM"],
           ["HINDUNILVR", "ITC", "NESTLEIND", "BRITANNIA", "DABUR"],
           ["SUNPHARMA", "CIPLA", "DRREDDY", "DIVISLAB", "LUPIN"]]
STOCKS = [s for group in SECTORS for s in group]
FACTORS = ["quality", "growth", "value", "trend", "flags"]

CAPITAL = 1_000_000
RISK_PER_TRADE = 0.01    # share of equity lost if the stop is hit
STOP_LOSS = 0.08
MAX_POSITIONS = 8
COST = 0.002             # per side: taxes, charges and slippage (assumed)
MAX_DRAWDOWN = 0.10      # sell everything and stop trading
MONTHLY_TARGET = 0.02
REPORT_LAG_MONTHS = 3    # annual results usable this long after year end


def load_prices():
    if not os.path.exists("prices.csv"):
        import yfinance as yf
        yf.download([s + ".NS" for s in STOCKS], start="2021-01-01",
                    auto_adjust=False).to_csv("prices.csv")
    p = pd.read_csv("prices.csv", header=[0, 1], index_col=0, parse_dates=True)

    def field(name):
        return p[name].rename(columns=lambda c: c.replace(".NS", ""))[STOCKS]

    close, adj = field("Close"), field("Adj Close")
    adj_open = field("Open") * adj / close     # same adjustment as the close
    return close, adj, adj_open


def load_annual(stock):
    d = pd.read_excel(f"fundamentals/{stock}.xlsx",
                      sheet_name="Data Sheet", header=None)

    def row(label):   # first match is the annual figure
        return d[d[0].astype(str).str.strip() == label].iloc[0, 1:].values

    f = pd.DataFrame({
        "sales": row("Sales"), "profit": row("Net profit"),
        "capital": row("Equity Share Capital"), "reserves": row("Reserves"),
        "debt": row("Borrowings"), "shares": row("Adjusted Equity Shares in Cr"),
    }, index=pd.to_datetime(row("Report Date")))
    return f[f.index.notna()].astype(float)


def score_annual(f):
    equity = f.capital + f.reserves
    quality = ((f.profit / equity > 0.15).astype(int)
               + (f.debt / equity < 1).astype(int) - 1)
    old_sales, old_profit = f.sales.shift(3), f.profit.shift(3)
    strong = (((f.sales / old_sales) ** (1 / 3) > 1.10)
              & ((f.profit / old_profit) ** (1 / 3) > 1.10))
    shrinking = (f.sales < old_sales) | (f.profit < old_profit)
    growth = pd.Series(np.select([strong, shrinking], [1.0, -1.0], 0.0), f.index)
    return quality.astype(float), growth.where(old_sales.notna())


def to_daily(s, dates):
    """Carry each annual value forward from the day it became public."""
    s = s.copy()
    s.index = s.index + pd.DateOffset(months=REPORT_LAG_MONTHS)
    return s.reindex(s.index.union(dates)).ffill().reindex(dates)


def build_factors(close, adj):
    dates = close.index
    quality, growth, pe = {}, {}, {}
    for s in STOCKS:
        f = load_annual(s)
        q, g = score_annual(f)
        quality[s], growth[s] = to_daily(q, dates), to_daily(g, dates)
        pe[s] = close[s] / to_daily(f.profit / f.shares, dates)
    pe = pd.DataFrame(pe)

    value = pd.DataFrame(0.0, index=dates, columns=STOCKS)
    for group in SECTORS:
        median = pe[group].where(pe[group] > 0).median(axis=1)
        value[group] = (pe[group].le(0.9 * median, axis=0).astype(float)
                        - pe[group].gt(1.1 * median, axis=0).astype(float))
    value = value.mask(pe < 0, -1).where(pe.notna())

    ma50, ma200 = adj.rolling(50).mean(), adj.rolling(200).mean()
    up = (adj > ma50) & (adj > ma200) & (ma50 > ma200)
    down = (adj < ma50) & (adj < ma200) & (ma50 < ma200)
    trend = (up.astype(float) - down.astype(float)).where(ma200.notna())

    flags = pd.DataFrame(0.0, index=dates, columns=STOCKS)
    if os.path.exists("red_flags.csv"):   # columns: date,stock,score,source
        events = pd.read_csv("red_flags.csv", parse_dates=["date"])
        for e in events.sort_values("date").itertuples():
            flags.loc[dates > e.date, e.stock] = e.score

    return {"quality": pd.DataFrame(quality),
            "growth": pd.DataFrame(growth), "value": value,
            "trend": trend, "flags": flags}


def decide(factors, use):
    """Return buy and sell signals (True/False per day and stock)."""
    total = sum(factors[k].fillna(0) for k in use)
    missing = sum(factors[k].isna().astype(int) for k in use)
    red = factors["flags"] == -1 if "flags" in use else total < -99
    valid = missing < 2
    buy = valid & ~red & (total >= 3)
    sell = valid & (red | (total < 0))
    return buy, sell, total


def reason(factors, use, day, stock, total):
    parts = [f"{k} {factors[k].at[day, stock]:+.0f}" for k in use
             if pd.notna(factors[k].at[day, stock])]
    return f"total {total.at[day, stock]:+.0f}: " + ", ".join(parts)


def backtest(factors, adj, adj_open, start, end, use=FACTORS):
    """Signals use one day's close; orders fill at the next day's open."""
    buy, sell, total = decide(factors, use)
    dates = adj.loc[start:end].index
    cash, peak, halted = CAPITAL, CAPITAL, False
    held, trades, curve = {}, [], {}

    def close_position(stock, day, price, why):
        nonlocal cash
        pos = held.pop(stock)
        proceeds = pos["qty"] * price * (1 - COST)
        cash += proceeds
        trades.append({"stock": stock, "entry": pos["day"], "exit": day,
                       "pnl": proceeds - pos["cost"],
                       "entry_reason": pos["why"], "exit_reason": why})

    for i, day in enumerate(dates):
        prev = dates[i - 1] if i else None
        if prev is not None:
            for s in list(held):
                price, stop = adj_open.at[day, s], held[s]["stop"]
                if np.isnan(price):
                    continue
                if halted:
                    close_position(s, day, price, "max drawdown limit")
                elif sell.at[prev, s]:
                    close_position(s, day, price,
                                   reason(factors, use, prev, s, total))
                elif adj.at[prev, s] <= stop:
                    close_position(s, day, price, "stop loss")

            if not halted:
                equity = cash + sum(p["qty"] * adj.at[prev, s]
                                    for s, p in held.items())
                ranked = total.loc[prev].sort_values(ascending=False).index
                for s in ranked:
                    price = adj_open.at[day, s]
                    if (len(held) >= MAX_POSITIONS or s in held
                            or not buy.at[prev, s] or np.isnan(price)):
                        continue
                    budget = min(equity * RISK_PER_TRADE / STOP_LOSS, cash)
                    qty = int(budget / (price * (1 + COST)))
                    if qty == 0:
                        continue
                    cost = qty * price * (1 + COST)
                    cash -= cost
                    held[s] = {"qty": qty, "day": day, "cost": cost,
                               "stop": price * (1 - STOP_LOSS),
                               "why": reason(factors, use, prev, s, total)}

        equity = cash + sum(p["qty"] * adj.ffill().at[day, s]
                            for s, p in held.items())
        curve[day] = equity
        peak = max(peak, equity)
        halted = halted or equity / peak - 1 <= -MAX_DRAWDOWN

    for s in list(held):   # value open trades at the last close
        close_position(s, dates[-1], adj.ffill().at[dates[-1], s], "period end")
    curve[dates[-1]] = cash
    return pd.Series(curve), pd.DataFrame(trades), halted


def stats(curve, trades):
    wins = (trades.pnl > 0).mean() if len(trades) else np.nan
    monthly = curve.resample("ME").last()
    monthly = monthly / monthly.shift(1).fillna(CAPITAL) - 1
    return {"return %": round((curve.iloc[-1] / CAPITAL - 1) * 100, 2),
            "max drawdown %": round((curve / curve.cummax() - 1).min() * 100, 2),
            "trades": len(trades), "win rate %": round(wins * 100, 1),
            "months hitting target %":
                round((monthly >= MONTHLY_TARGET).mean() * 100, 1),
            }, monthly


def main():
    final = "--final" in sys.argv
    start, end = ("2025-01-01", "2026-12-31") if final else (
        "2022-01-01", "2024-12-31")
    name = "unseen" if final else "build"
    os.makedirs("results", exist_ok=True)

    close, adj, adj_open = load_prices()
    factors = build_factors(close, adj)
    curve, trades, halted = backtest(factors, adj, adj_open, start, end)
    summary, monthly = stats(curve, trades)

    hold = adj.loc[start:end].ffill()
    hold = (hold / hold.iloc[0]).mean(axis=1) * CAPITAL * (1 - COST)

    print(f"\n{name.upper()} {start} to {end}")
    print(pd.Series(summary).to_string())
    print(f"drawdown limit hit: {halted}")
    print(f"buy and hold all 15: {(hold.iloc[-1] / CAPITAL - 1) * 100:.2f}%, "
          f"max drawdown {(hold / hold.cummax() - 1).min() * 100:.2f}%")
    yearly = curve.resample("YE").last()
    print("\nprofit by year (Rs)")
    print((yearly - yearly.shift(1).fillna(CAPITAL)).round(0).to_string())

    trades.to_csv(f"results/{name}_trades.csv", index=False)
    monthly.to_csv(f"results/{name}_monthly_returns.csv")
    plt.figure(figsize=(10, 5))
    plt.plot(curve, label="5-factor system")
    plt.plot(hold, label="Buy and hold")
    plt.title(f"{name} period: portfolio value (Rs)")
    plt.legend()
    plt.savefig(f"results/{name}_equity.png", dpi=150)

    if not final:   # factor test on build data only
        rows = {"all five": summary}
        for k in FACTORS:
            use = [f for f in FACTORS if f != k]
            c, t, _ = backtest(factors, adj, adj_open, start, end, use)
            rows[f"without {k}"] = stats(c, t)[0]
        table = pd.DataFrame(rows).T
        table.to_csv("results/factor_test.csv")
        print("\n" + table.to_string())


if __name__ == "__main__":
    main()
