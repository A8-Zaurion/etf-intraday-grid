# -*- coding: utf-8 -*-
"""用准确的 T+0 ETF 名单扫描日内漂移"""
import urllib.request, urllib.parse, json, ssl, time, statistics, csv, os, functools
CTX=ssl.create_default_context(); CTX.check_hostname=False; CTX.verify_mode=ssl.CERT_NONE
def get(u,retry=3):
    for k in range(retry):
        try:
            r=urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"})
            return json.loads(urllib.request.urlopen(r,timeout=20,context=CTX).read().decode("utf-8","ignore"))
        except Exception:
            if k==retry-1: return None
            time.sleep(1)

# 准确 T+0 名单（跨境/债券/黄金/商品期货/货币）
T0 = {
 # 跨境 QDII
 "513100":"纳指ETF国泰","513500":"标普500ETF博时","513050":"中概互联ETF易方达",
 "513180":"恒生科技ETF华夏","513130":"恒生科技ETF华泰","513010":"恒生科技ETF易方达",
 "513330":"恒生互联网ETF华夏","159920":"恒生ETF华夏","159941":"纳指ETF广发",
 "513300":"纳斯达克ETF华夏","513520":"日经ETF华夏","159866":"日经ETF工银",
 "513030":"德国ETF华安","513080":"法国ETF华安","159509":"纳指科技ETF景顺",
 "159687":"亚太精选ETF南方","513390":"纳指100ETF博时","513880":"日经225ETF",
 "159740":"恒生科技ETF大成","159742":"恒生科技ETF博时","513380":"恒生科技ETF广发",
 # 债券
 "511010":"国债ETF国泰","511260":"十年国债ETF","511090":"30年国债ETF鹏扬",
 "511380":"可转债ETF博时","511220":"城投债ETF海富通","511360":"短融ETF海富通",
 "511130":"30年国债ETF博时","511020":"国债ETF平安","159972":"5年地方债ETF鹏华",
 "511180":"上证可转债ETF","511060":"5年地方债ETF海富通",
 # 黄金 / 商品期货
 "518880":"黄金ETF华安","159934":"黄金ETF易方达","518800":"黄金基金ETF国泰",
 "159980":"有色期货ETF大成","159981":"能源化工ETF建信","159985":"豆粕ETF华夏",
 # 货币
 "511990":"华宝添益","511880":"银华日利","511660":"建信添益","511700":"货币ETF平安",
}

def kline(code):
    sid=("1."+code) if code.startswith("5") else ("0."+code)
    q={"secid":sid,"klt":"101","fqt":"1","lmt":"800","end":"20500101",
       "fields1":"f1,f2,f3,f4,f5","fields2":"f51,f52,f53,f54,f55"}
    d=get("https://push2his.eastmoney.com/api/qt/stock/kline/get?"+urllib.parse.urlencode(q))
    if not d: return []
    ks=(d.get("data") or {}).get("klines") or []
    out=[]
    for k in ks:
        p=k.split(",")
        try: out.append((p[0],float(p[1]),float(p[2])))
        except: pass
    return out

res=[]
for code,name in T0.items():
    k=kline(code)
    if len(k)<120: 
        print(f"  {code} {name} 数据不足({len(k)})")
        continue
    inr=[];on=[]
    for j in range(1,len(k)):
        pc,o,c=k[j-1][2],k[j][1],k[j][2]
        if pc<=0 or o<=0: continue
        inr.append((c/o-1)*100); on.append((o/pc-1)*100)
    ic=(functools.reduce(lambda a,b:a*(1+b/100),inr,1.0)-1)*100
    oc=(functools.reduce(lambda a,b:a*(1+b/100),on,1.0)-1)*100
    res.append(dict(code=code,name=name,n=len(inr),ic=ic,oc=oc,
                    avg=statistics.mean(inr),sd=statistics.stdev(inr),
                    win=sum(1 for x in inr if x>0)/len(inr)*100))
    time.sleep(0.12)

out=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","03_回测结果","t0_scan_exact.csv"))
with open(out,"w",newline="",encoding="utf-8-sig") as f:
    w=csv.writer(f)
    w.writerow(["代码","名称","天数","日内累计%","隔夜累计%","日内日均bp","日波动bp","日内胜率%"])
    for r in sorted(res,key=lambda x:-x["ic"]):
        w.writerow([r["code"],r["name"],r["n"],round(r["ic"],1),round(r["oc"],1),
                    round(r["avg"]*100,2),round(r["sd"]*100,1),round(r["win"],1)])

print(f"\n扫描 {len(res)} 只 T+0 ETF，按日内累计排序：\n")
print(f"{'代码':<8}{'名称':<20}{'天':>5}{'日内%':>9}{'隔夜%':>9}{'日内bp':>8}{'波动bp':>8}{'胜率':>6}")
for r in sorted(res,key=lambda x:-x["ic"]):
    print(f"{r['code']:<8}{r['name'][:18]:<20}{r['n']:>5}{r['ic']:>8.1f}%{r['oc']:>8.1f}%{r['avg']*100:>7.1f}{r['sd']*100:>8.1f}{r['win']:>5.0f}%")

pos=[r for r in res if r["ic"]>0]
print(f"\n日内为正: {len(pos)}/{len(res)} 只")
for r in sorted(pos,key=lambda x:-x["ic"]):
    print(f"  {r['code']} {r['name'][:16]}  日内{r['ic']:+.1f}%  日均{r['avg']*100:+.2f}bp  胜率{r['win']:.0f}%  波动{r['sd']*100:.1f}bp")
