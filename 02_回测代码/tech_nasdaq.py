# -*- coding: utf-8 -*-
"""纳指/标普 ETF 技术策略矩阵（446天，滑点分档）"""
import csv, os, statistics, collections, sys
sys.path.insert(0, r"C:/Users/44924/Desktop/ETF日内研究/02_回测代码")
from strict_backtest import cluster_bootstrap
RES=r"C:/Users/44924/Desktop/ETF日内研究/03_回测结果"
CODES=["513300","159509","513500","159941","513390"]

def load(c):
    d=collections.defaultdict(list)
    with open(os.path.join(RES,f"bars5m_{c}.csv"),encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            d[r["date"][:8]].append((int(r["date"].split("_")[1]),float(r["open"]),
                                     float(r["high"]),float(r["low"]),float(r["close"])))
    for k in d: d[k].sort()
    return d
DATA={c:load(c) for c in CODES}
DAYS=sorted(set().union(*[set(v) for v in DATA.values()]))

def ma_at(b,i,n):
    if i<n-1: return None
    return sum(x[4] for x in b[i-n+1:i+1])/n
def ma15(b,i,n):
    if i<n*3-1: return None
    return sum(b[j][4] for j in range(i-(n*3)+1,i+1,3))/n
def ema(x,n):
    k=2/(n+1);o=[x[0]]
    for v in x[1:]: o.append(v*k+o[-1]*(1-k))
    return o
def kdj(b,i,n=9):
    if i<n: return None,None
    ks=[];ds=[]
    for j in range(i-n+1,i+1):
        hi=max(x[2] for x in b[j-n+1:j+1]);lo=min(x[3] for x in b[j-n+1:j+1])
        rsv=(b[j][4]-lo)/(hi-lo)*100 if hi>lo else 50
        k=(2/3)*(ks[-1] if ks else 50)+(1/3)*rsv; d=(2/3)*(ds[-1] if ds else 50)+(1/3)*k
        ks.append(k);ds.append(d)
    return ks[-1],ds[-1]
def boll(b,i,n=20,k=2.0):
    if i<n-1: return None,None,None
    v=[x[4] for x in b[i-n+1:i+1]]
    m=statistics.mean(v);sd=statistics.stdev(v)
    return m-k*sd,m,m+k*sd

def sim(bars,entry,exitf,slip,stop=0.015):
    n=len(bars)
    if n<40: return []
    O=[b[1] for b in bars];C=[b[4] for b in bars];L=[b[3] for b in bars]
    c=(0.5+slip)/10000
    res=[];pos=0;ep=0
    for i in range(20,n-1):
        if pos==0:
            try:
                if entry(bars,i): pos=1;ep=O[i+1]*(1+c)
            except Exception: pass
        else:
            if L[i]<=ep*(1-stop):
                res.append(ep*(1-stop)*(1-c)/ep-1);pos=0;continue
            try:
                if exitf(bars,i,ep): res.append(O[i+1]*(1-c)/ep-1);pos=0
            except Exception: pass
    if pos==1: res.append(C[-1]*(1-c)/ep-1)
    return res

def run(entry,exitf,slip):
    allr=[];pd_={}
    for c in CODES:
        for d in sorted(DATA[c]):
            r=sim(DATA[c][d],entry,exitf,slip)
            if r: allr+=r;pd_.setdefault(d,[]).extend(r)
    if len(allr)<50: return None
    nav=1.0
    for x in allr: nav*=(1+x)
    w=sum(1 for x in allr if x>0)
    bs=cluster_bootstrap({d:[statistics.mean(pd_[d])] for d in pd_},n_boot=800)
    lo=bs[0]*10000 if bs else float('nan')
    return len(allr),w/len(allr)*100,statistics.mean(allr)*10000,(nav-1)*100,lo

# 策略定义
STRATS=[]
def add(nm,e,x): STRATS.append((nm,e,x))

def mk_ma(s,l):
    def e(b,i):
        a,c=ma_at(b,i,s),ma_at(b,i,l);a2,c2=ma_at(b,i-1,s),ma_at(b,i-1,l)
        return None not in (a,c,a2,c2) and a2<=c2 and a>c
    def x(b,i,ep):
        a,c=ma_at(b,i,s),ma_at(b,i,l);a2,c2=ma_at(b,i-1,s),ma_at(b,i-1,l)
        return None not in (a,c,a2,c2) and a2>=c2 and a<c
    return e,x
for s,l in [(5,10),(8,16),(5,20)]:
    add(f"MA{s}/{l}",*mk_ma(s,l))

def mk_macd(mode):
    def e(b,i):
        C=[x[4] for x in b[:i+1]]
        if len(C)<30: return False
        dif=[a-c for a,c in zip(ema(C,12),ema(C,26))];dea=ema(dif,9)
        if mode=="cross": return dif[-1]>dea[-1] and dif[-2]<=dea[-2]
        return dif[-1]>0 and dif[-2]<=0
    def x(b,i,ep):
        C=[x[4] for x in b[:i+1]]
        dif=[a-c for a,c in zip(ema(C,12),ema(C,26))];dea=ema(dif,9)
        if mode=="cross": return dif[-1]<dea[-1] and dif[-2]>=dea[-2]
        return dif[-1]<0 and dif[-2]>=0
    return e,x
add("MACD金叉",*mk_macd("cross"))
add("MACD过零轴",*mk_macd("zero"))

for lo_,hi_ in [(20,80),(30,70)]:
    def e(b,i,lo_=lo_):
        k,d=kdj(b,i); return k is not None and k<lo_ and k>d
    def x(b,i,ep,hi_=hi_):
        k,d=kdj(b,i); return k is not None and k>hi_
    add(f"KDJ K<{lo_}",e,x)

for kk in [2.0,2.5]:
    def e(b,i,kk=kk):
        l,m,u=boll(b,i,20,kk); return l is not None and b[i][4]<l
    def x(b,i,ep,kk=kk):
        l,m,u=boll(b,i,20,kk); return m is not None and b[i][4]>m
    add(f"布林带{kk}下轨",e,x)

def e_res(b,i):
    a5,c5=ma_at(b,i,5),ma_at(b,i,10);a15,c15=ma15(b,i,5),ma15(b,i,10)
    a5p,c5p=ma_at(b,i-1,5),ma_at(b,i-1,10)
    if None in (a5,c5,a15,c15,a5p,c5p): return False
    return a5p<=c5p and a5>c5 and a15>c15
def x_res(b,i,ep):
    a5,c5=ma_at(b,i,5),ma_at(b,i,10)
    return a5 is not None and c5 is not None and a5<c5
add("多周期共振",e_res,x_res)

def e_sp(b,i,th=30):
    return i>=1 and (b[i][4]/b[i-1][4]-1)*10000>th
def x_sp(b,i,ep,th=30):
    return (b[i][4]/b[i-1][4]-1)*10000<-th
add("涨速30bp",e_sp,x_sp)

print(f"样本 {len(DAYS)} 天 ({DAYS[0]}~{DAYS[-1]})  5只纳指/标普ETF")
print(f"{'策略':<16}{'滑点':>6}{'笔数':>7}{'胜率':>7}{'均笔bp':>9}{'累计%':>10}{'下界bp':>9}")
for nm,e,x in STRATS:
    for slip in [0,2,4]:
        r=run(e,x,slip)
        if not r: continue
        flag="🟢" if r[4]>0 else "🔴"
        print(f"{nm:<16}{str(slip)+'bp':>6}{r[0]:>7}{r[1]:>6.0f}%{r[2]:>9.2f}{r[3]:>9.1f}%{r[4]:>8.1f} {flag}")
    print()
