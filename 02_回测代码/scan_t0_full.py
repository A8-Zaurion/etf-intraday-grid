# -*- coding: utf-8 -*-
"""全市场 T+0 ETF 扫描（按东财板块准确分区）"""
import urllib.request, urllib.parse, json, ssl, time, statistics, functools, csv, os

CTX = ssl.create_default_context(); CTX.check_hostname=False; CTX.verify_mode=ssl.CERT_NONE

def get(u, retry=3):
    for k in range(retry):
        try:
            r = urllib.request.Request(u, headers={"User-Agent":"Mozilla/5.0"})
            return json.loads(urllib.request.urlopen(r, timeout=15, context=CTX).read().decode("utf-8","ignore"))
        except Exception:
            if k == retry-1: return None
            time.sleep(0.6)
    return None

# 板块：MK0022=货币 MK0023=QDII跨境 MK0024=黄金 全部 T+0
#       MK0021=国内ETF，其中债券/商品期货 T+0，股票型 T+1
BOARDS = [("b:MK0023","跨境"), ("b:MK0022","货币"), ("b:MK0024","黄金"), ("b:MK0021","境内")]

def fetch_board(fs):
    out = []
    for pn in range(1, 30):
        q = {"pn":str(pn),"pz":"100","po":"1","np":"1","fltt":"2","invt":"2","fid":"f6",
             "fs":fs,"fields":"f12,f14"}
        d = get("https://push2.eastmoney.com/api/qt/clist/get?" + urllib.parse.urlencode(q))
        if not d or not d.get("data"): break
        rows = d["data"]["diff"]
        if not rows: break
        out += [(str(x["f12"]), x["f14"]) for x in rows]
        if len(rows) < 100: break
        time.sleep(0.08)
    return out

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
                            h=float(p[3]), l=float(p[4]), amt=float(p[6])))
        except Exception: pass
    return out

# 境内板块里的 T+0：债券 + 商品期货
BOND_KW = ["债"]
COMM_KW = ["豆粕","能源化工","有色期货","原油","商品","白银","农业期货"]

rows = []
t0_total = 0
for fs, board in BOARDS:
    lst = fetch_board(fs)
    print(f"{board}({fs}): {len(lst)} 只")
    for i, (code, name) in enumerate(lst):
        is_t0 = False
        sub = board
        if board in ("跨境", "货币", "黄金"):
            is_t0 = True
        else:
            if any(k in name for k in BOND_KW):
                is_t0 = True; sub = "债券"
            elif any(k in name for k in COMM_KW):
                is_t0 = True; sub = "商品"
        if not is_t0: continue
        t0_total += 1
        k = kline(code)
        if len(k) < 120: continue
        px = k[-1]["c"]
        if px <= 0: continue
        inr, on, amps, amts = [], [], [], []
        for j in range(1, len(k)):
            pc, o, c, h, l = k[j-1]["c"], k[j]["o"], k[j]["c"], k[j]["h"], k[j]["l"]
            if pc <= 0 or o <= 0: continue
            inr.append((c/o-1)*100); on.append((o/pc-1)*100)
            amps.append((h-l)/o*100); amts.append(k[j]["amt"])
        if len(inr) < 120: continue
        rows.append(dict(code=code, name=name, board=sub, n=len(inr), px=px,
                         tick=0.001/px*10000, amt=statistics.mean(amts)/1e8,
                         amp=statistics.mean(amps),
                         ic=(functools.reduce(lambda a,b:a*(1+b/100), inr, 1.0)-1)*100,
                         oc=(functools.reduce(lambda a,b:a*(1+b/100), on, 1.0)-1)*100,
                         iavg=statistics.mean(inr)*100, isd=statistics.stdev(inr),
                         iwin=sum(1 for x in inr if x>0)/len(inr)*100))
        time.sleep(0.04)
    print(f"  完成，累计有效 {len(rows)}")

OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "03_回测结果", "t0_full_scan.csv"))
with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["代码","名称","类型","天数","价格","跳动bp","日均额亿","日均振幅%","日内累计%","隔夜累计%","日内日均bp","日波动%","日内胜率%"])
    for r in sorted(rows, key=lambda x:-x["amp"]):
        w.writerow([r["code"],r["name"],r["board"],r["n"],round(r["px"],3),round(r["tick"],1),
                    round(r["amt"],2),round(r["amp"],2),round(r["ic"],1),round(r["oc"],1),
                    round(r["iavg"],2),round(r["isd"],2),round(r["iwin"],1)])

print(f"\nT+0 标的总数 {t0_total}，有效数据 {len(rows)} 只 -> {OUT}\n")
print(f"{'代码':<7}{'名称':<20}{'类':<5}{'价':>7}{'跳动':>6}{'额亿':>7}{'振幅':>6}{'日内bp':>8}{'隔夜%':>8}{'波动':>6}{'胜率':>6}")
for r in sorted(rows, key=lambda x:-x["amp"]):
    print(f"{r['code']:<7}{r['name'][:18]:<20}{r['board']:<5}{r['px']:>7.3f}{r['tick']:>6.1f}"
          f"{r['amt']:>7.2f}{r['amp']:>6.2f}{r['iavg']:>8.2f}{r['oc']:>8.1f}{r['isd']:>6.2f}{r['iwin']:>5.0f}%")
