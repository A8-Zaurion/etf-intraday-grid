# -*- coding: utf-8 -*-
"""批量拉取候选标的 1 分钟数据"""
import sys, os, csv, calendar, time
sys.path.insert(0, r"C:/Users/44924/Desktop/stockdb/pybao")
from stock_sdk import rd, init

OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "03_回测结果"))
CODES = ["513310","513780","520700","159570","520500","513090","513120",
         "159509","513520","159612","513180","159937"]

def fetch(code, s, e, retry=3):
    for k in range(retry):
        try:
            r = rd.get_data(code, start=s, end=e, frequency="1m")
            return r if isinstance(r, list) else []
        except Exception:
            if k == retry-1: return []
            time.sleep(0.8)
    return []

init("127.0.0.1", 7899)
for code in CODES:
    allrows = {}
    for y in range(2025, 2027):
        for m in range(1, 13):
            if (y, m) < (2025, 1) or (y, m) > (2026, 11): continue
            s, e = f"{y}{m:02d}01", f"{y}{m:02d}{calendar.monthrange(y, m)[1]:02d}"
            for r in fetch(code, s, e):
                allrows[str(r["date"])] = r
    ts = sorted(allrows)
    p = os.path.join(OUT, f"bars1m_{code}.csv")
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["date","open","high","low","close","volume"])
        for t in ts:
            r = allrows[t]
            w.writerow([t, r["open"], r["high"], r["low"], r["close"], r["volume"]])
    days = sorted({t[:8] for t in ts})
    print(f"{code}: {len(ts)} 条, {len(days)} 天 ({days[0] if days else '-'}~{days[-1] if days else '-'})")
