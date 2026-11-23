# -*- coding: utf-8 -*-
"""拉取纳指/标普 ETF 的 1 分钟数据并聚合 5 分钟"""
import sys, os, json, time, csv, calendar
sys.path.insert(0, r"C:/Users/44924/Desktop/stockdb/pybao")
from stock_sdk import rd, init
OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "03_回测结果"))
CODES = {"513300":"纳斯达克华夏","159509":"纳指科技景顺","513500":"标普500博时","159941":"纳指广发","513390":"纳指100博时"}

def fetch(code,s,e,retry=3):
    for k in range(retry):
        try:
            r=rd.get_data(code,start=s,end=e,frequency="1m")
            return r if isinstance(r,list) else []
        except Exception:
            if k==retry-1: return []
            time.sleep(1)
    return []

def to5m(rows):
    b={}
    for r in rows:
        ts=str(r["date"]); hh,mm=int(ts[8:10]),int(ts[10:12])
        idx=(hh*60+mm-1)//5
        if idx==113: idx=114
        if idx==155: idx=156
        b.setdefault((ts[:8],idx),[]).append(r)
    out=[]
    for (d,i) in sorted(b):
        g=b[(d,i)]
        out.append({"date":f"{d}_{i:04d}","open":g[0]["open"],"high":max(x["high"] for x in g),
                    "low":min(x["low"] for x in g),"close":g[-1]["close"],
                    "volume":sum(x["volume"] for x in g)})
    return out

init("127.0.0.1",7899)
for code,name in CODES.items():
    all5=[];tot=0
    for y in range(2025,2027):
        for m in range(1,13):
            if (y,m)<(2025,1) or (y,m)>(2026,11): continue
            s,e=f"{y}{m:02d}01",f"{y}{m:02d}{calendar.monthrange(y,m)[1]:02d}"
            rows=fetch(code,s,e)
            tot+=len(rows); all5+=to5m(rows)
    seen={b["date"]:b for b in all5}
    all5=[seen[k] for k in sorted(seen)]
    days=sorted({b["date"][:8] for b in all5})
    p=os.path.join(OUT,f"bars5m_{code}.csv")
    with open(p,"w",newline="",encoding="utf-8-sig") as f:
        w=csv.writer(f); w.writerow(["date","open","high","low","close","volume"])
        for b in all5: w.writerow([b["date"],b["open"],b["high"],b["low"],b["close"],b["volume"]])
    print(f"{code} {name}: 1分钟{tot}条 -> 5分钟{len(all5)}根, {len(days)}天 ({days[0] if days else '-'}~{days[-1] if days else '-'})")
