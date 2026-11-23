# -*- coding: utf-8 -*-
"""
1 分钟级日内回测：涨速信号 + 极短持仓
数据源：本地 stockdb（需 stockdb.exe 运行）
成本：0.5bp 单边 = 1bp 往返
"""
import sys, os, csv, statistics, collections

sys.path.insert(0, r"C:\Users\44924\Desktop\stockdb\pybao")
from stock_sdk import rd, init

RES = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "..", "03_回测结果"))
CODES = ["513180", "513130", "513010", "159740"]
COST = 0.00005   # 单边 0.5bp


def pull(code):
    """按月拉全部 1 分钟数据"""
    out = {}
    for y, m in [(2025, mm) for mm in range(4, 13)] + [(2026, mm) for mm in range(1, 12)]:
        s, e = f"{y}{m:02d}01", f"{y}{m:02d}31"
        try:
            rows = rd.get_data(code, start=s, end=e, frequency="1m")
        except Exception:
            continue
        if not isinstance(rows, list):
            continue
        for r in rows:
            d = str(r["date"])
            out.setdefault(d[:8], []).append(
                (int(d[8:]), float(r["open"]), float(r["high"]),
                 float(r["low"]), float(r["close"])))
    for k in out:
        out[k].sort()
    return out


def sim_day(bars, th_bp, hold_min, mode="momentum"):
    """1分钟级：信号后下一分钟开盘买入，持有 hold_min 分钟后卖出"""
    n = len(bars)
    if n < hold_min + 3:
        return []
    O = [b[1] for b in bars]
    C = [b[4] for b in bars]
    res = []
    i = 1
    while i < n - hold_min - 1:
        r_bp = (C[i] / C[i - 1] - 1) * 10000
        sig = (r_bp > th_bp) if mode == "momentum" else (r_bp < -th_bp)
        if sig:
            buy = O[i + 1] * (1 + COST)
            j = min(i + 1 + hold_min, n - 1)
            sell = C[j] * (1 - COST)
            res.append(sell / buy - 1)
            i = j + 1
        else:
            i += 1
    return res


def main():
    init("127.0.0.1", 7899)
    data = {}
    for c in CODES:
        print(f"拉取 {c} ...", flush=True)
        data[c] = pull(c)
        days = len(data[c])
        bars = sum(len(v) for v in data[c].values())
        print(f"  {days} 天 / {bars} 根 1分钟")

    print(f"\n{'策略':<34}{'笔数':>7}{'日均笔':>7}{'胜率':>7}{'均笔bp':>9}{'毛>本':>7}{'累计%':>9}")
    rows = []
    for mode, mname in [("momentum", "涨速"), ("reversal", "跌速")]:
        for th in [10, 20, 30, 50, 80]:
            for hm in [1, 2, 3, 5]:
                allr = []
                ndays = 0
                for c in CODES:
                    for d in sorted(data[c]):
                        r = sim_day(data[c][d], th, hm, mode)
                        if r:
                            allr += r
                            ndays += 1
                if len(allr) < 100:
                    continue
                nav = 1.0
                for x in allr:
                    nav *= (1 + x)
                w = sum(1 for x in allr if x > 0)
                avg = statistics.mean(allr) * 10000
                gross = avg + 1.0   # 加回 1bp 成本看毛利
                name = f"{mname}{th}bp 持有{hm}分"
                flag = "🟢" if gross > 2 else ("🟡" if gross > 1.5 else "🔴")
                print(f"{name:<34}{len(allr):>7}{len(allr)/ndays:>7.1f}{w/len(allr)*100:>6.0f}%"
                      f"{avg:>9.2f}{gross:>7.1f}{(nav-1)*100:>8.2f}% {flag}")
                rows.append((name, len(allr), avg, gross, (nav - 1) * 100))

    out = os.path.join(RES, "minute_backtest.csv")
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["策略", "笔数", "均笔净bp", "均笔毛bp", "累计%"])
        for r in rows:
            w.writerow([r[0], r[1], round(r[2], 2), round(r[3], 2), round(r[4], 2)])
    print(f"\n已保存 {out}")


if __name__ == "__main__":
    main()
