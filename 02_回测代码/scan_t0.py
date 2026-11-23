# -*- coding: utf-8 -*-
"""扫描全市场 T+0 类 ETF 的日内/隔夜收益结构，找日内漂移为正的标的"""
import urllib.request, urllib.parse, json, ssl, time, statistics, csv, os

CTX = ssl.create_default_context(); CTX.check_hostname=False; CTX.verify_mode=ssl.CERT_NONE
def get(u, retry=2):
    for k in range(retry):
        try:
            r = urllib.request.Request(u, headers={"User-Agent":"Mozilla/5.0"})
            return json.loads(urllib.request.urlopen(r, timeout=20, context=CTX).read().decode("utf-8","ignore"))
        except Exception as e:
            if k==retry-1: return None
            time.sleep(1)

# 1. 拿 ETF 全量列表
all_etf = []
for pn in range(1, 5):
    q = {"pn":str(pn),"pz":"500","po":"1","np":"1","fltt":"2","invt":"2","fid":"f6",
         "fs":"b:MK0021","fields":"f12,f14,f2,f3,f6"}
    d = get("https://push2.eastmoney.com/api/qt/clist/get?"+urllib.parse.urlencode(q))
    if not d or not d.get("data"): break
    rows = d["data"]["diff"]
    if not rows: break
    all_etf += [(str(x["f12"]), x["f14"], x.get("f6") or 0) for x in rows]
    if len(rows) < 500: break
    time.sleep(0.2)
print(f"ETF 总数 {len(all_etf)}")

KW = ["纳斯达克","纳指","标普","恒生","日经","德国","法国","中概","港股","恒指",
      "亚洲","亚太","东南亚","美国","欧洲","沙特","印度","越南","海外","全球",
      "国债","债","城投","短融","可转债","信用债",
      "黄金","白银","豆粕","有色","能源化工","原油","商品","货币","日利","添益"]
cand = [x for x in all_etf if any(k in x[1] for k in KW)]
print(f"候选 T+0 类 {len(cand)} 只\n")

# 2. 逐只拉日线
def kline(code):
    sid = ("1."+code) if code.startswith("5") else ("0."+code)
    q = {"secid":sid,"klt":"101","fqt":"1","lmt":"800","end":"20500101",
         "fields1":"f1,f2,f3,f4,f5","fields2":"f51,f52,f53,f54,f55"}
    d = get("https://push2his.eastmoney.com/api/qt/stock/kline/get?"+urllib.parse.urlencode(q))
    if not d: return []
    ks = (d.get("data") or {}).get("klines") or []
    out = []
    for k in ks:
        p = k.split(",")
        out.append((p[0], float(p[1]), float(p[2])))  # date, open, close
    return out

res = []
for i, (code, name, amt) in enumerate(cand):
    k = kline(code)
    if len(k) < 120: continue
    on = []; inr = []
    for j in range(1, len(k)):
        pc = k[j-1][2]; o = k[j][1]; c = k[j][2]
        if pc<=0 or o<=0: continue
        inr.append((c/o-1)*100)
        on.append((o/pc-1)*100)
    if len(inr) < 120: continue
    res.append({
        "code":code, "name":name, "n":len(inr), "amt":amt/1e8,
        "inr_cum":(lambda: (lambda v: (v-1)*100)(__import__('functools').reduce(lambda a,b:a*(1+b/100), inr, 1.0)))(),
        "on_cum":(lambda: (lambda v: (v-1)*100)(__import__('functools').reduce(lambda a,b:a*(1+b/100), on, 1.0)))(),
        "inr_avg":statistics.mean(inr), "inr_sd":statistics.stdev(inr),
        "inr_win":sum(1 for x in inr if x>0)/len(inr)*100,
    })
    if (i+1) % 20 == 0: print(f"  已扫 {i+1}/{len(cand)}")
    time.sleep(0.15)

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "03_回测结果", "t0_scan.csv")
out = os.path.normpath(out)
with open(out,"w",newline="",encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["代码","名称","天数","日均额亿","日内累计%","隔夜累计%","日内日均bp","日波动bp","日内胜率%"])
    for r in sorted(res, key=lambda x:-x["inr_cum"]):
        w.writerow([r["code"],r["name"],r["n"],round(r["amt"],1),round(r["inr_cum"],1),
                    round(r["on_cum"],1),round(r["inr_avg"]*100,2),round(r["inr_sd"]*100,1),
                    round(r["inr_win"],1)])

print(f"\n完成 {len(res)} 只，已保存 {out}\n")
print(f"{'代码':<8}{'名称':<18}{'天数':>5}{'额亿':>7}{'日内累计%':>10}{'隔夜累计%':>10}{'日内bp':>8}{'胜率':>7}")
for r in sorted(res, key=lambda x:-x["inr_cum"])[:20]:
    print(f"{r['code']:<8}{r['name'][:16]:<18}{r['n']:>5}{r['amt']:>7.1f}{r['inr_cum']:>9.1f}%{r['on_cum']:>9.1f}%{r['inr_avg']*100:>7.1f}{r['inr_win']:>6.0f}%")
print("\n--- 日内最差 8 只 ---")
for r in sorted(res, key=lambda x:x["inr_cum"])[:8]:
    print(f"{r['code']:<8}{r['name'][:16]:<18}{r['n']:>5}{r['amt']:>7.1f}{r['inr_cum']:>9.1f}%{r['on_cum']:>9.1f}%{r['inr_avg']*100:>7.1f}{r['inr_win']:>6.0f}%")
