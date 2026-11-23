# -*- coding: utf-8 -*-
"""日内网格交易回测（真实资金账户，限价单假设：不付买卖价差，只付佣金）"""
import csv, os, statistics, collections

RES = r"C:\Users\44924\Desktop\ETF日内研究\03_回测结果"
CODES = ["513180", "513130", "513010", "159740"]
CAPITAL = 100000.0


def load(c):
    d = collections.defaultdict(list)
    with open(os.path.join(RES, f"bars5m_{c}.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            d[r["date"][:8]].append((int(r["date"].split("_")[1]), float(r["open"]),
                                     float(r["high"]), float(r["low"]), float(r["close"])))
    for k in d:
        d[k].sort()
    return d


DATA = {c: load(c) for c in CODES}


def grid_day(bars, step_pct, max_units=5, cost_bp=0.5):
    """
    日内网格：
      以开盘价为轴，上方每格卖 1 份、下方每格买 1 份
      初始持有 max_units//2 份
      收盘强制清仓
    返回 (当日收益率, 交易笔数)
    """
    n = len(bars)
    if n < 10:
        return 0.0, 0
    base = bars[0][1]
    if base <= 0:
        return 0.0, 0
    step = base * step_pct / 100.0
    unit_cash = CAPITAL / max_units
    init_units = max_units // 2
    c = cost_bp / 10000.0

    cash = CAPITAL
    shares = 0.0

    if init_units > 0:
        buy_amt = init_units * unit_cash
        shares = buy_amt * (1 - c) / base
        cash -= buy_amt

    trades = 0
    prev_units = init_units

    for i in range(1, n):
        price = bars[i][4]
        if price <= 0:
            continue
        lvl = int((price - base) / step)
        target_units = max(0, min(max_units, init_units - lvl))
        if target_units == prev_units:
            continue

        target_shares = target_units * unit_cash / price
        delta = target_shares - shares
        if abs(delta) < 1e-9:
            prev_units = target_units
            continue

        if delta > 0:
            amt = delta * price
            if amt > cash:
                amt = cash
                delta = amt * (1 - c) / price
            cash -= amt
            shares += delta * (1 - c)
        else:
            sell_sh = min(-delta, shares)
            amt = sell_sh * price
            shares -= sell_sh
            cash += amt * (1 - c)
        trades += 1
        prev_units = target_units

    if shares > 0:
        cash += shares * bars[-1][4] * (1 - c)
        shares = 0.0
        trades += 1

    return cash / CAPITAL - 1, trades


def main():
    days_all = sorted(set().union(*[set(v) for v in DATA.values()]))
    print(f"样本 {len(days_all)} 天 {days_all[0]}~{days_all[-1]}")
    print("限价单假设：不付买卖价差，只付 0.5bp 佣金\n")

    print(f"{'标的':<8}{'格距':<7}{'笔数':>7}{'日均笔':>8}{'胜日率':>8}{'日收益bp':>10}{'累计%':>10}{'年化%':>8}{'回撤%':>8}")
    for code in CODES:
        days = sorted(DATA[code])
        for step in [0.3, 0.5, 0.8, 1.0, 1.5, 2.0]:
            rets = []
            tot_tr = 0
            for d in days:
                r, t = grid_day(DATA[code][d], step)
                rets.append(r)
                tot_tr += t
            if not rets:
                continue
            nav = 1.0
            cum = 1.0
            peak = 1.0
            dd = 0
            for r in rets:
                nav *= (1 + r)
                cum *= (1 + r)
                peak = max(peak, cum)
                dd = min(dd, cum / peak - 1)
            ann = (nav ** (252 / len(rets)) - 1) * 100
            wr = sum(1 for x in rets if x > 0) / len(rets) * 100
            print(f"{code:<8}{str(step)+'%':<7}{tot_tr:>7}{tot_tr/len(days):>8.1f}"
                  f"{wr:>7.0f}%{statistics.mean(rets)*10000:>10.1f}{(nav-1)*100:>9.1f}%"
                  f"{ann:>7.1f}%{dd*100:>7.2f}%")
        print()


if __name__ == "__main__":
    main()
