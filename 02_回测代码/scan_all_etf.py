# -*- coding: utf-8 -*-
"""全市场 ETF 扫描：价格/流动性/振幅/日内漂移，筛出网格候选"""
import urllib.request, urllib.parse, json, ssl, time, statistics, functools, csv, os

CTX = ssl.create_default_context(); CTX.check_hostname=False; CTX.verify_mode=ssl.CERT_NONE

def get(u, retry=3):
    for k in range(retry):
        try:
            r = urllib.request.Request(u, headers={"User-Agent":"Mozilla/5.0"})
            return json.loads(urllib.request.urlopen(r, timeout=15, context=CTX).read().decode("utf-8","ignore"))
        except Exception:
            if k == retry-1: return None
            time.sleep(0.8)
    return None

# 1. 全市场 ETF 列表
all_etf = []
for pn in range(1, 26):
    q = {"pn":str(pn),"pz":"100","po":"1","np":"1","fltt":"2","invt":"2","fid":"f6",
         "fs":"b:MK0021","fields":"f12,f14"}
    d = get("https://push2.eastmoney.com/api/qt/clist/get?" + urllib.parse.urlencode(q))
    if not d or not d.get("data"): break
    rows = d["data"]["diff"]
    if not rows: break
    all_etf += [(str(x["f12"]), x["f14"]) for x in rows]
    if len(rows) < 100: break
    time.sleep(0.1)
print(f"全市场 ETF: {len(all_etf)} 只")

# 2. 逐只拉日线
def kline(code, lmt="600"):
    sid = ("1."+code) if code[0] in "56" else ("0."+code)
    q = {"secid":sid,"klt":"101","fqt":"1","lmt":lmt,"end":"20500101",
         "fields1":"f1,f2,f3,f4,f5","fields2":"f51,f52,f53,f54,f55,f56,f57"}
    d = get("https://push2his.eastmoney.com/api/qt/stock/kline/get?" + urllib.parse.urlencode(q))
    if not d: return []
    ks = (d.get("data") or {}).get("klines") or []
    out = []
    for k in ks:
        p = k.split(",")
        try:
            out.append(dict(d=p[0], o=float(p[1]), c=float(p[2]),
                            h=float(p[3]), l=float(p[4]), vol=float(p[5]), amt=float(p[6])))
        except Exception: pass
    return out

rows = []
t0 = time.time()
for i, (code, name) in enumerate(all_etf):
    k = kline(code)
    if len(k) < 120: continue
    px = k[-1]["c"]
    if px <= 0: continue
    inr = []; on = []; amps = []; amts = []
    for j in range(1, len(k)):
        prev_c, o, c, h, l = k[j-1]["c"], k[j]["o"], k[j]["c"], k[j]["h"], k[j]["l"]
        if prev_c <= 0 or o <= 0: continue
        o_ = o if o > 0 else prev_c
        inr.append((c/o_-1)*100)
        on.append((o_/prev_c-1)*100)
        amps.append((h-l)/o_*100)
        amts.append(k[j]["amt"])
    if len(inr) < 120: continue
    ic = (functools.reduce(lambda a,b: a*(1+b/100), inr, 1.0)-1)*100
    tick_bp = 0.001/px*10000
    rows.append(dict(code=code, name=name, n=len(inr), px=px, tick=tick_bp,
                     amt=statistics.mean(amts)/1e8, amp=statistics.mean(amps),
                     ic=ic, iavg=statistics.mean(inr)*100,
                     isd=statistics.stdev(inr), iwin=sum(1 for x in inr if x>0)/len(inr)*100,
                     oc=(functools.reduce(lambda a,b: a*(1+b/100), on, 1.0)-1)*100))
    if (i+1) % 100 == 0:
        print(f"  已扫 {i+1}/{len(all_etf)}  用时 {time.time()-t0:.0f}s")
    time.sleep(0.05)

OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "03_回测结果", "all_etf_scan.csv"))
with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["代码","名称","天数","价格","跳动bp","日均额亿","日均振幅%","日内累计%","隔夜累计%","日内日均bp","日波动%","日内胜率%"])
    for r in sorted(rows, key=lambda x:-x["amt"]):
        w.writerow([r["code"],r["name"],r["n"],round(r["px"],3),round(r["tick"],1),
                    round(r["amt"],2),round(r["amp"],2),round(r["ic"],1),round(r["oc"],1),
                    round(r["iavg"],2),round(r["isd"],2),round(r["iwin"],1)])
print(f"\n有效标的 {len(rows)} 只，已存 {OUT}")

# 3. 网格候选筛选
print("\n=== 筛选条件 ===")
print("价格 1.5~15 元（跳动 0.7~6.7bp）")
print("日均成交额 > 3000 万（能挂单成交）")
print("日均振幅 > 1.2%（有格可网格）")
cand = [r for r in rows if 1.5 <= r["px"] <= 15 and r["amt"] >= 0.3 and r["amp"] >= 1.2]
cand.sort(key=lambda x: -x["amp"])
print(f"\n符合条件 {len(cand)} 只，按振幅排序前 40：\n")
print(f"{'代码':<8}{'名称':<18}{'价格':>7}{'跳动bp':>8}{'额亿':>8}{'振幅%':>7}{'日内%':>9}{'波动%':>7}")
for r in cand[:40]:
    print(f"{r['code']:<8}{r['name'][:16]:<18}{r['px']:>7.3f}{r['tick']:>8.1f}"
          f"{r['amt']:>8.2f}{r['amp']:>7.2f}{r['ic']:>8.1f}%{r['isd']:>7.2f}")
