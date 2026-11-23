# -*- coding: utf-8 -*-
"""最终汇总：两种口径分开算，避免权重失真"""
import sys, os, json, statistics, random, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from strict_backtest import load_all, simulate, cluster_bootstrap, TARGETS

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "03_回测结果", "bars_cache.json")
CACHE = os.path.normpath(CACHE)

def get_data():
    if os.path.exists(CACHE):
        with open(CACHE, encoding="utf-8") as f:
            raw = json.load(f)
        return {k: {d: [tuple(x) for x in v] for d, v in dm.items()} for k, dm in raw.items()}
    d = load_all()
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return d

data = get_data()
days_all = sorted(set().union(*[set(v) for v in data.values()]))
print(f"样本: {len(days_all)} 个交易日  {days_all[0]} ~ {days_all[-1]}")
print(f"标的: {len(data)} 只恒生科技ETF   成本: 0.5bp单边(万0.5)\n")

def run(up, sp=None, tp=None):
    """返回 (单笔列表, {日: {标的: 日收益}})"""
    trades = []
    per_day_code = {}
    for code, dmap in data.items():
        for d in sorted(dmap):
            tr = simulate(dmap[d], up, up, stop_pct=sp, trail_pct=tp)
            if tr:
                trades.extend(tr)
                nav = 1.0
                for x in tr:
                    nav *= (1 + x)
                per_day_code.setdefault(d, {})[code] = nav - 1
    return trades, per_day_code

def equity(days, per_day_code):
    nav = 1.0
    for d in days:
        if d in per_day_code:
            nav *= (1 + statistics.mean(per_day_code[d].values()))
    return (nav - 1) * 100

def btrades(per_day_code, days):
    dt = {}
    for d in days:
        if d in per_day_code:
            dt[d] = list(per_day_code[d].values())
    return cluster_bootstrap(dt, n_boot=1500)

rows = []
print(f"{'参数':<24}{'笔数':>6}{'交易日':>7}{'胜率':>7}{'均笔bp':>9}{'盈亏比':>7}{'组合%':>9}{'90%下界':>10}{'判定':>9}")
cases = []
for up in [0.4, 0.5, 0.6, 0.7, 0.8]:
    cases.append((f"涨速{up}%", up, None, None))
for up in [0.5, 0.6, 0.7]:
    for sp in [1.0, 1.5]:
        cases.append((f"涨速{up}%+硬止损{sp}%", up, sp, None))
for up in [0.5, 0.6, 0.7]:
    for tp in [1.0, 1.5]:
        cases.append((f"涨速{up}%+移动止损{tp}%", up, None, tp))

for name, up, sp, tp in cases:
    tr, pdc = run(up, sp, tp)
    if not tr:
        continue
    w = [x for x in tr if x > 0]
    l = [x for x in tr if x <= 0]
    avg = statistics.mean(tr) * 10000
    pf = (sum(w) / abs(sum(l))) if l else 9.99
    eq = equity(days_all, pdc)
    bs = btrades(pdc, days_all)
    lo = bs[0] if bs else float("nan")
    vd = "🟢通过" if (bs and lo > 0) else "🔴未通过"
    print(f"{name:<24}{len(tr):>6}{len(pdc):>7}{len(w)/len(tr)*100:>6.0f}%{avg:>9.1f}{pf:>7.2f}{eq:>8.2f}%{lo:>9.1f}{vd:>9}")
    rows.append([name, len(tr), len(pdc), round(len(w)/len(tr)*100, 1), round(avg, 1),
                 round(pf, 2), round(eq, 2), round(lo, 1) if bs else "", vd])

out = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "..", "03_回测结果", "final_summary.csv"))
with open(out, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["参数", "笔数", "涉及交易日", "胜率%", "均笔净收益bp", "盈亏比", "组合收益%", "90%下界bp", "判定"])
    w.writerows(rows)
print(f"\n已保存: {out}")

# 基准：不做任何交易的日内买入持有
bh = 1.0
for c, dmap in data.items():
    pass
nav_bh = 1.0
for d in days_all:
    rs = []
    for c, dmap in data.items():
        if d in dmap:
            b = dmap[d]
            rs.append(b[-1][3] / b[0][0] - 1)
    if rs:
        nav_bh *= (1 + statistics.mean(rs))
print(f"\n基准·每日开盘买收盘卖(不做任何择时): {(nav_bh-1)*100:+.2f}%")
