# -*- coding: utf-8 -*-
"""389 个交易日（19 个月）长样本严格回测"""
import sys, os, csv, statistics, random

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from strict_backtest import simulate, cluster_bootstrap

RES = os.path.normpath(os.path.join(HERE, "..", "03_回测结果"))
CODES = ["513180", "513130", "513010", "159740", "513380", "159742", "159741", "513580"]


def load_local():
    data = {}
    for c in CODES:
        p = os.path.join(RES, f"bars5m_{c}.csv")
        dmap = {}
        with open(p, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                d = r["date"][:8]
                dmap.setdefault(d, []).append(
                    (float(r["open"]), float(r["high"]), float(r["low"]),
                     float(r["close"]), float(r["volume"])))
        data[c] = dmap
    return data


def run(data, up, sp=None, tp=None, cost=0.5):
    trades, per_day = [], {}
    for code, dmap in data.items():
        for d in sorted(dmap):
            tr = simulate(dmap[d], up, up, stop_pct=sp, trail_pct=tp, cost_bp=cost)
            if tr:
                trades.extend(tr)
                nav = 1.0
                for x in tr:
                    nav *= (1 + x)
                per_day.setdefault(d, {})[code] = nav - 1
    return trades, per_day


def equity(days, per_day):
    nav = 1.0
    for d in days:
        if d in per_day:
            nav *= (1 + statistics.mean(per_day[d].values()))
    return (nav - 1) * 100


def boot(per_day, days, n=2000):
    dt = {d: list(per_day[d].values()) for d in days if d in per_day}
    return cluster_bootstrap(dt, n_boot=n)


def main():
    data = load_local()
    days = sorted(set().union(*[set(v) for v in data.values()]))
    print(f"样本: {len(days)} 个交易日  {days[0]} ~ {days[-1]}  ({len(data)} 只 ETF)")
    print(f"成本: 0.5bp 单边  |  止损额外滑点 1bp  |  收盘强平\n")

    cases = []
    for up in [0.4, 0.5, 0.6, 0.7, 0.8, 1.0]:
        cases.append((f"涨速{up}%", up, None, None))
    for up in [0.5, 0.6, 0.7]:
        for sp in [1.0, 1.5]:
            cases.append((f"涨速{up}%+硬止损{sp}%", up, sp, None))
    for up in [0.5, 0.6, 0.7]:
        cases.append((f"涨速{up}%+移动止损1.0%", up, None, 1.0))

    print(f"{'参数':<22}{'笔数':>7}{'交易日':>7}{'胜率':>7}{'均笔bp':>9}{'盈亏比':>7}{'组合%':>9}{'90%下界':>10}{'判定':>9}")
    best = None
    for name, up, sp, tp in cases:
        tr, pd_ = run(data, up, sp, tp)
        if not tr:
            continue
        w = [x for x in tr if x > 0]; l = [x for x in tr if x <= 0]
        avg = statistics.mean(tr) * 10000
        pf = (sum(w) / abs(sum(l))) if l else 9.99
        eq = equity(days, pd_)
        bs = boot(pd_, days)
        lo = bs[0] if bs else float("nan")
        vd = "🟢通过" if (bs and lo > 0) else "🔴未通过"
        print(f"{name:<22}{len(tr):>7}{len(pd_):>7}{len(w)/len(tr)*100:>6.0f}%{avg:>9.1f}"
              f"{pf:>7.2f}{eq:>8.2f}%{lo:>9.1f}{vd:>9}")
        if bs and (best is None or lo > best[1]):
            best = (name, lo, up, sp, tp, len(tr), eq, avg, pf)

    if best:
        name, lo, up, sp, tp, n, eq, avg, pf = best
        print(f"\n最优: {name}  笔数{n}  组合{eq:+.2f}%  均笔{avg:+.1f}bp  下界{lo:+.1f}bp")
        tr, pd_ = run(data, up, sp, tp)
        h = len(days) // 2
        print("\n=== 分段检验 ===")
        for nm, seg in [("前段", days[:h]), ("后段", days[h:])]:
            e = equity(seg, pd_)
            pool = []
            for d in seg:
                if d in pd_:
                    pool.extend([pd_[d][c] for c in pd_[d]])
            b = boot(pd_, seg, 800)
            print(f"  {nm} {len(seg)}天 {len(pool)}笔  组合{e:+.2f}%  下界{(b[0] if b else float('nan')):+.1f}bp")
        print("\n=== 逐只 ===")
        for c in CODES:
            t = []
            for d in sorted(data[c]):
                t += simulate(data[c][d], up, up, stop_pct=sp, trail_pct=tp)
            if t:
                nav = 1.0
                for d in sorted(data[c]):
                    x = simulate(data[c][d], up, up, stop_pct=sp, trail_pct=tp)
                    if x:
                        nav *= (1 + statistics.mean(x))
                w = sum(1 for v in t if v > 0)
                print(f"  {c}: {len(t)}笔 胜率{w/len(t)*100:.0f}% 累计{(nav-1)*100:+.2f}% 均笔{statistics.mean(t)*10000:+.0f}bp")


if __name__ == "__main__":
    main()
