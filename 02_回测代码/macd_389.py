# -*- coding: utf-8 -*-
"""389 天 MACD 日内策略，含滑点分档（限价单 vs 市价单）"""
import sys, os, csv, statistics, collections
HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,HERE)
from strict_backtest import cluster_bootstrap
RES=os.path.normpath(os.path.join(HERE,"..","03_回测结果"))
CODES=["513180","513130","513010","159740","513380","159742","159741","513580"]

def load5(c):
    d=collections.defaultdict(list)
    with open(os.path.join(RES,f"bars5m_{c}.csv"),encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            d[r["date"][:8]].append((int(r["date"].split("_")[1]),float(r["open"]),
                                     float(r["high"]),float(r["low"]),float(r["close"])))
    for k in d: d[k].sort()
    return d
DATA={c:load5(c) for c in CODES}

def ema(x,n):
    k=2/(n+1); o=[x[0]]
    for v in x[1:]: o.append(v*k+o[-1]*(1-k))
    return o

def sim(bars,f,s,sig,mode,slip_bp,cost_bp=0.5,hold_max=None):
    """mode: cross=金叉 zero=过零轴 hist=柱翻红"""
    n=len(bars)
    if n<max(s,sig)+5: return []
    C=[b[4] for b in bars]; O=[b[1] for b in bars]
    dif=[a-b2 for a,b2 in zip(ema(C,f),ema(C,s))]
    dea=ema(dif,sig)
    cost=(cost_bp+slip_bp)/10000
    res=[];pos=0;ep=0;ei=0
    for i in range(1,n-1):
        if mode=="cross":
            up=dif[i]>dea[i] and dif[i-1]<=dea[i-1]; dn=dif[i]<dea[i] and dif[i-1]>=dea[i-1]
        elif mode=="zero":
            up=dif[i]>0 and dif[i-1]<=0; dn=dif[i]<0 and dif[i-1]>=0
        else:
            h1,h0=dif[i]-dea[i],dif[i-1]-dea[i-1]
            up=h1>0 and h0<=0; dn=h1<0 and h0>=0
        if pos==0 and up:
            pos=1;ep=O[i+1]*(1+cost);ei=i
        elif pos==1 and (dn or (hold_max and i-ei>=hold_max)):
            res.append(O[i+1]*(1-cost)/ep-1);pos=0
    if pos==1: res.append(C[-1]*(1-cost)/ep-1)
    return res

def run_all(f,s,sig,mode,slip,hold_max=None):
    allr=[];perday={}
    for c in CODES:
        for d in sorted(DATA[c]):
            r=sim(DATA[c][d],f,s,sig,mode,slip,hold_max=hold_max)
            if r:
                allr+=r; perday.setdefault(d,[]).extend(r)
    return allr,perday

print("=== 5分钟 MACD（389天，8只ETF）===")
print(f"{'信号':<16}{'滑点':>6}{'笔数':>7}{'胜率':>7}{'均笔bp':>9}{'累计%':>10}{'90%下界':>9}")
for mode,nm in [("cross","金叉"),("zero","过零轴"),("hist","柱翻红")]:
    for slip in [0,5,10,20]:
        allr,pd_=run_all(12,26,9,mode,slip)
        if len(allr)<50: continue
        nav=1.0
        for x in allr: nav*=(1+x)
        w=sum(1 for x in allr if x>0)
        bs=cluster_bootstrap({d:[statistics.mean(pd_[d])] for d in pd_},n_boot=800)
        lo=bs[0]*10000 if bs else float('nan')
        print(f"{nm:<16}{str(slip)+'bp':>6}{len(allr):>7}{w/len(allr)*100:>6.0f}%{statistics.mean(allr)*10000:>9.2f}{(nav-1)*100:>9.1f}%{lo:>8.1f}")
    print()
