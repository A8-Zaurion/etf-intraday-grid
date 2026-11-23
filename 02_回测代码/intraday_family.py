# -*- coding: utf-8 -*-
"""389 天日内策略全家族回测（全部日内平仓，不留仓）"""
import sys, os, csv, statistics, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from strict_backtest import cluster_bootstrap

RES = os.path.normpath(os.path.join(HERE, "..", "03_回测结果"))
CODES = ["513180", "513130", "513010", "159740", "513380", "159742", "159741", "513580"]
COST_BP = 0.5
SLIP_BP = 1.0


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
DAYS = sorted(set().union(*[set(v) for v in DATA.values()]))


def simulate_generic(bars, entry_fn, exit_fn, stop_pct=None, max_trades=99,
                     cost_bp=COST_BP, slip_bp=SLIP_BP):
    """日内通用回测：入场下一根开盘，出场下一根开盘；止损用保守模型；收盘强平"""
    n = len(bars)
    if n < 20:
        return []
    O = [b[1] for b in bars]
    H = [b[2] for b in bars]
    L = [b[3] for b in bars]
    C = [b[4] for b in bars]
    cost = cost_bp / 10000.0
    slip = slip_bp / 10000.0
    trades = []
    pos = False
    ep = 0.0
    entry_i = 0
    cnt = 0

    for i in range(2, n - 1):
        if not pos:
            if cnt < max_trades and entry_fn(bars, i):
                entry_i = i + 1
                ep = O[entry_i] * (1 + cost)
                pos = True
                cnt += 1
            continue
        if i < entry_i:
            continue
        # 止损（保守模型：跳空按开盘，盘中触及再扣滑点）
        if stop_pct:
            sp = ep * (1 - stop_pct / 100.0)
            if O[i] <= sp:
                trades.append((O[i] * (1 - cost)) / ep - 1)
                pos = False
                continue
            if L[i] <= sp:
                trades.append((sp * (1 - slip) * (1 - cost)) / ep - 1)
                pos = False
                continue
        if exit_fn(bars, i, ep, entry_i):
            px = O[i + 1] if i + 1 < n else C[i]
            trades.append((px * (1 - cost)) / ep - 1)
            pos = False
    if pos:
        trades.append((C[-1] * (1 - cost)) / ep - 1)
    return trades


def vwap_until(bars, i):
    """从当日首根到第 i 根的成交量加权均价"""
    v = 0.0
    pv = 0.0
    for j in range(0, i + 1):
        px = bars[j][4]
        vol = bars[j][5] if len(bars[j]) > 5 else 1.0
        v += vol
        pv += px * vol
    return pv / v if v else bars[i][4]


def run(data, entry_fn, exit_fn, stop_pct=None, max_trades=99):
    trades, per_day = [], {}
    for code, dmap in data.items():
        for d in sorted(dmap):
            tr = simulate_generic(dmap[d], entry_fn, exit_fn, stop_pct, max_trades)
            if tr:
                trades.extend(tr)
                nav = 1.0
                for x in tr:
                    nav *= (1 + x)
                per_day.setdefault(d, {})[code] = nav - 1
    return trades, per_day


def report(name, trades, per_day):
    if not trades:
        print(f"{name:<28}{'无交易':>10}")
        return None
    days = sorted(per_day)
    nav = 1.0
    cum = 1.0
    peak = 1.0
    dd = 0
    for d in days:
        r = statistics.mean(per_day[d].values())
        nav *= (1 + r)
        cum *= (1 + r)
        peak = max(peak, cum)
        dd = min(dd, cum / peak - 1)
    w = [x for x in trades if x > 0]
    l = [x for x in trades if x <= 0]
    bs = cluster_bootstrap({d: list(per_day[d].values()) for d in days}, n_boot=1500)
    lo = bs[0] if bs else float("nan")
    vd = "🟢" if (bs and lo > 0) else "🔴"
    print(f"{name:<28}{len(trades):>7}{len(days):>7}{len(w)/len(trades)*100:>6.0f}%"
          f"{statistics.mean(trades)*10000:>9.1f}{dd*100:>8.2f}%{(nav-1)*100:>9.2f}%{lo:>9.2f} {vd}")
    return lo


def main():
    print(f"样本 {len(DAYS)} 天 {DAYS[0]}~{DAYS[-1]}  成本0.5bp单边  全部日内平仓\n")
    print(f"{'策略':<28}{'笔数':>7}{'交易日':>7}{'胜率':>7}{'均笔bp':>9}{'回撤%':>9}{'组合%':>10}{'90%下界':>9}")

    # 1. VWAP 回归：跌破 VWAP X% 买入，回到 VWAP 卖出
    for x in [0.3, 0.5, 0.8]:
        def ent(b, i, x=x):
            if i < 6:
                return False
            return b[i][4] < vwap_until(b, i) * (1 - x / 100)
        def ext(b, i, ep, ei):
            return b[i][4] >= vwap_until(b, i)
        t, p = run(DATA, ent, ext, stop_pct=1.5)
        report(f"VWAP回归 跌{x}%买", t, p)

    # 2. 日内反转：跌 X% 买，涨 X% 卖（对称）
    for x in [0.5, 0.8, 1.0]:
        def ent(b, i, x=x):
            if i < 2:
                return False
            return (b[i][4] / b[i - 1][4] - 1) * 100 < -x
        def ext(b, i, ep, ei, x=x):
            return (b[i][4] / b[i - 1][4] - 1) * 100 > x or b[i][4] <= ep * 0.985
        t, p = run(DATA, ent, ext, stop_pct=1.5)
        report(f"日内反转 跌{x}%买涨{x}%卖", t, p)

    # 3. 开盘区间突破 ORB
    for N in [6, 12]:
        def ent(b, i, N=N):
            if i < N:
                return False
            hi = max(b[j][2] for j in range(N))
            return b[i][4] > hi
        def ext(b, i, ep, ei, N=N):
            lo = min(b[j][3] for j in range(max(0, i - N), i + 1))
            return b[i][4] < lo or b[i][4] <= ep * 0.985
        t, p = run(DATA, ent, ext, stop_pct=1.5)
        report(f"开盘区间突破 N={N}", t, p)

    # 4. 日内双均线
    def ma_at(b, i, n):
        if i < n - 1:
            return None
        return sum(x[4] for x in b[i - n + 1:i + 1]) / n

    for s, l in [(5, 10), (3, 8)]:
        def ent(b, i, s=s, l=l):
            a, c = ma_at(b, i, s), ma_at(b, i, l)
            a2, c2 = ma_at(b, i - 1, s), ma_at(b, i - 1, l)
            if None in (a, c, a2, c2):
                return False
            return a2 <= c2 and a > c
        def ext(b, i, ep, ei, s=s, l=l):
            a, c = ma_at(b, i, s), ma_at(b, i, l)
            a2, c2 = ma_at(b, i - 1, s), ma_at(b, i - 1, l)
            if None in (a, c, a2, c2):
                return False
            return (a2 >= c2 and a < c) or b[i][4] <= ep * 0.985
        t, p = run(DATA, ent, ext, stop_pct=1.5)
        report(f"日内均线 MA{s}/{l}", t, p)

    # 5. 涨速 + 每天限次
    for th, mt in [(0.6, 1), (0.6, 2), (0.8, 1)]:
        def ent(b, i, th=th):
            if i < 2:
                return False
            return (b[i][4] / b[i - 1][4] - 1) * 100 > th
        def ext(b, i, ep, ei, th=th):
            return (b[i][4] / b[i - 1][4] - 1) * 100 < -th or b[i][4] <= ep * 0.985
        t, p = run(DATA, ent, ext, stop_pct=1.5, max_trades=mt)
        report(f"涨速{th}% 每日限{mt}次", t, p)

    # 6. 早盘半小时后才做（避开开盘）
    def ent6(b, i):
        return i >= 6 and (b[i][4] / b[i - 1][4] - 1) * 100 > 0.6
    def ext6(b, i, ep, ei):
        return (b[i][4] / b[i - 1][4] - 1) * 100 < -0.6 or b[i][4] <= ep * 0.985
    t, p = run(DATA, ent6, ext6, stop_pct=1.5)
    report("涨速0.6% 开盘30分钟后", t, p)


if __name__ == "__main__":
    main()
