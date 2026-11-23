# -*- coding: utf-8 -*-
import urllib.request, urllib.parse, json, ssl, time, statistics, csv, os
CTX = ssl.create_default_context(); CTX.check_hostname=False; CTX.verify_mode=ssl.CERT_NONE
def get(u, retry=3):
    for k in range(retry):
        try:
            r = urllib.request.Request(u, headers={"User-Agent":"Mozilla/5.0"})
            return json.loads(urllib.request.urlopen(r, timeout=20, context=CTX).read().decode("utf-8","ignore"))
        except Exception:
            if k==retry-1: return None
            time.sleep(1)

all_etf = []
for pn in range(1, 16):
    q = {"pn":str(pn),"pz":"100","po":"1","np":"1","fltt":"2","invt":"2","fid":"f6",
         "fs":"b:MK0021","fields":"f12,f14,f6"}
    d = get("https://push2.eastmoney.com/api/qt/clist/get?"+urllib.parse.urlencode(q))
    if not d or not d.get("data"): break
    rows = d["data"]["diff"]
    if not rows: break
    all_etf += [(str(x["f12"]), x["f14"], x.get("f6") or 0) for x in rows]
    time.sleep(0.15)
print(f"ETF 总数 {len(all_etf)}")

# T+0 精确识别：跨境/债券/商品期货/货币；排除股票型
CROSS = ["纳斯达克","纳指","标普","恒生","日经","德国","法国","中概","港股","恒指",
         "亚洲","亚太","东南亚","美国","欧洲","沙特","印度","越南","海外","全球","H股"]
BOND  = ["国债","城投债","短融","可转债","信用债","政金债","地方债","公司债"]
COMM  = ["黄金ETF","黄金基金","金ETF","白银","豆粕","能源化工","有色期货","原油","商品"]
MONEY = ["货币","日利","添益","保证金","现金"]
EXCL  = ["黄金股","有色金属","煤炭","钢铁","银行","证券","医药","白酒","芯片","军工","地产","红利","低波"]

def is_t0(name):
    if any(k in name for k in EXCL): 
        # 例外：有色期货ETF 含"有色"但不含"有色金属"全称
        pass
    if any(k in name for k in CROSS): return True
    if any(k in name for k in BOND): return True
    if any(k in name for k in COMM): return True
    if any(k in name for k in MONEY): return True
    return False

cand = [(c,n,a) for c,n,a in all_etf if is_t0(n) and not any(k in n for k in ["黄金股"])]
print(f"识别 T+0 类 {len(cand)} 只\n")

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
        try: out.append((p[0], float(p[1]), float(p[2])))
        except: pass
    return out

res = []
for i,(code,name,amt) in enumerate(cand):
    k = kline(code)
    if len(k) < 120: continue
    inr=[]; on=[]
    for j in range(1,len(k)):
        pc,o,c = k[j-1][2], k[j][1], k[j][2]
        if pc<=0 or o<=0: continue
        inr.append((c/o-1)*100); on.append((o/pc-1)*100)
    if len(inr)<120: continue
    import functools
    ic = (functools.reduce(lambda a,b:a*(1+b/100), inr, 1.0)-1)*100
    oc = (functools.reduce(lambda a,b:a*(1+b/100), on, 1.0)-1)*100
    res.append(dict(code=code,name=name,n=len(inr),amt=amt/1e8,ic=ic,oc=oc,
                    avg=statistics.mean(inr),sd=statistics.stdev(inr),
                    win=sum(1 for x in inr if x>0)/len(inr)*100))
    if (i+1)%30==0: print(f"  {i+1}/{len(cand)}")
    time.sleep(0.12)

out = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","03_回测结果","t0_scan.csv"))
with open(out,"w",newline="",encoding="utf-8-sig") as f:
    w=csv.writer(f)
    w.writerow(["代码","名称","天数","日均额亿","日内累计%","隔夜累计%","日内日均bp","日波动bp","日内胜率%"])
    for r in sorted(res,key=lambda x:-x["ic"]):
        w.writerow([r["code"],r["name"],r["n"],round(r["amt"],1),round(r["ic"],1),round(r["oc"],1),
                    round(r["avg"]*100,2),round(r["sd"]*100,1),round(r["win"],1)])
print(f"\n完成 {len(res)} 只 -> {out}\n")
print(f"{'代码':<8}{'名称':<20}{'天':>5}{'额亿':>7}{'日内%':>9}{'隔夜%':>9}{'日内bp':>8}{'胜率':>6}")
for r in sorted(res,key=lambda x:-x["ic"])[:18]:
    print(f"{r['code']:<8}{r['name'][:18]:<20}{r['n']:>5}{r['amt']:>7.1f}{r['ic']:>8.1f}%{r['oc']:>8.1f}%{r['avg']*100:>7.1f}{r['win']:>5.0f}%")
print("\n--- 日内最差 6 只 ---")
for r in sorted(res,key=lambda x:x["ic"])[:6]:
    print(f"{r['code']:<8}{r['name'][:18]:<20}{r['n']:>5}{r['amt']:>7.1f}{r['ic']:>8.1f}%{r['oc']:>8.1f}%{r['avg']*100:>7.1f}{r['win']:>5.0f}%")
