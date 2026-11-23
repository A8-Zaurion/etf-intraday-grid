# -*- coding: utf-8 -*-
"""
从本地 stockdb 拉取恒生科技 ETF 的 1 分钟 K 线，聚合成 5 分钟存盘
数据源：C:\\Users\\44924\\Desktop\\stockdb（需先启动 stockdb.exe）
"""
import sys, os, json, time, csv

sys.path.insert(0, r"C:\Users\44924\Desktop\stockdb\pybao")
from stock_sdk import rd, init

OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "..", "03_回测结果"))
CODES = ["513180", "513130", "513010", "159740", "513380", "159742", "159741", "513580"]

MONTHS = []
y, m = 2025, 4
while (y, m) <= (2026, 11):
    MONTHS.append((y, m))
    m += 1
    if m > 12:
        m = 1; y += 1


def month_range(y, m):
    import calendar
    last = calendar.monthrange(y, m)[1]
    return f"{y}{m:02d}01", f"{y}{m:02d}{last:02d}"


def fetch(code, s, e, retry=3):
    for k in range(retry):
        try:
            r = rd.get_data(code, start=s, end=e, frequency="1m")
            if isinstance(r, list):
                return r
            return []
        except Exception as ex:
            if k == retry - 1:
                print(f"    {code} {s}~{e} 失败: {ex}")
            time.sleep(1)
    return []


def to5m(rows):
    """1分钟 -> 5分钟：按 5 根一组聚合，休市断点用时间戳对齐"""
    out = []
    if not rows:
        return out
    buckets = {}
    for r in rows:
        ts = str(r["date"])
        # 093100 -> 桶 0935；用 (分钟-1)//5 对齐到 09:35 收盘
        hh, mm = int(ts[8:10]), int(ts[10:12])
        idx = (hh * 60 + mm - 1) // 5
        # 09:30 开盘集合竞价并入首根 09:35；13:00 休市边界并入 13:05
        if idx == 113:
            idx = 114
        if idx == 155:
            idx = 156
        buckets.setdefault((ts[:8], idx), []).append(r)
    for (d, idx) in sorted(buckets):
        b = buckets[(d, idx)]
        out.append({
            "date": f"{d}_{idx:04d}",
            "open": b[0]["open"],
            "high": max(x["high"] for x in b),
            "low": min(x["low"] for x in b),
            "close": b[-1]["close"],
            "volume": sum(x["volume"] for x in b),
        })
    return out


def main():
    init("127.0.0.1", 7899)
    t0 = time.time()
    summary = []
    for code in CODES:
        all5 = []
        total1m = 0
        fails = []
        for (y, m) in MONTHS:
            s, e = month_range(y, m)
            rows = fetch(code, s, e)
            if not rows:
                continue
            total1m += len(rows)
            all5.extend(to5m(rows))
        # 去重排序
        seen = {}
        for b in all5:
            seen[b["date"]] = b
        all5 = [seen[k] for k in sorted(seen)]
        days = sorted({b["date"][:8] for b in all5})
        p = os.path.join(OUT, f"bars5m_{code}.csv")
        with open(p, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["date", "open", "high", "low", "close", "volume"])
            for b in all5:
                w.writerow([b["date"], b["open"], b["high"], b["low"], b["close"], b["volume"]])
        summary.append((code, total1m, len(all5), len(days),
                        days[0] if days else "-", days[-1] if days else "-"))
        print(f"{code}: 1分钟{total1m}条 -> 5分钟{len(all5)}根, {len(days)}个交易日 "
              f"({days[0] if days else '-'} ~ {days[-1] if days else '-'})")

    print(f"\n耗时 {time.time()-t0:.1f} 秒")
    print(f"{'代码':<8}{'1分钟条数':>10}{'5分钟根数':>10}{'交易日':>8}  区间")
    for c, a, b, d, s, e in summary:
        print(f"{c:<8}{a:>10}{b:>10}{d:>8}  {s}~{e}")


if __name__ == "__main__":
    main()
