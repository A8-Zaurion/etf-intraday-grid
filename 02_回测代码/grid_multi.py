# -*- coding: utf-8 -*-
"""多标的日内网格回测（1 分钟严格触格）"""
import csv, os, statistics, collections, random

RES = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "03_回测结果"))
CAPITAL = 100000.0
COST = 0.5/10000
MAX_UNITS = 5
INIT_UNITS = 2

def load1m(c):
    d = collections.defaultdict(list)
    p = os.path.join(RES, f"bars1m_{c}.csv")
    if not os.path.exists(p): return {}
    with open(p, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            d[r["date"][:8]].append((r["date"], float(r["open"]), float(r["high"]),
                                     float(r["low"]), float(r["close"])))
    for k in d: d[k].sort(key=lambda x: x[0])
    return d

def grid_day(bars, step_pct):
    n = len(bars)
    if n < 10: return 0.0, 0
    base = bars[0][1]
    if base <= 0: return 0.0, 0
    step = base*step_pct/100.0
    unit = CAPITAL/MAX_UNITS
    shares = INIT_UNITS*unit*(1-COST)/base
    cash = CAPITAL - INIT_UNITS*unit
    trades = 0
    for i in range(1, n):
        h, l, cl = bars[i][2], bars[i][3], bars[i][4]
        lvl_hi = int((h-base)/step)
        lvl_lo = int((l-base)/step)
        acts = []
        for lvl in range(0, lvl_lo-1, -1): acts.append(("B", lvl))
        for lvl in range(0, lvl_hi+1): acts.append(("S", lvl))
        if not acts: continue
        has_b = any(a[0]=="B" for a in acts)
        has_s = any(a[0]=="S" for a in acts)
        if has_b and has_s: acts = [acts[0]]   # 同根只走一个方向
        for side, lvl in acts:
            px = base + lvl*step
            tgt = max(0, min(MAX_UNITS, INIT_UNITS-lvl))
            cur = shares*px/unit
            if side=="B" and tgt > cur+0.01:
                amt = min((tgt-cur)*unit, cash)
                sh = amt/px; cash -= amt; shares += sh*(1-COST); trades += 1
            elif side=="S" and tgt < cur-0.01:
                ss = min((cur-tgt)*unit/px, shares)
                cash += ss*px*(1-COST); shares -= ss; trades += 1
    if shares > 0:
        cash += shares*bars[-1][4]*(1-COST); trades += 1
    return cash/CAPITAL-1, trades

def run(code, step, dat=None):
    if dat is None: dat = load1m(code)
    if not dat: return None
    per = {}; tr = 0
    for d in sorted(dat):
        r, t = grid_day(dat[d], step); per[d] = r; tr += t
    ds = sorted(per); rs = [per[d] for d in ds]
    nav = 1.0; cum = 1.0; peak = 1.0; dd = 0
    for r in rs:
        nav *= (1+r); cum *= (1+r); peak = max(peak, cum); dd = min(dd, cum/peak-1)
    return dict(nav=(nav-1)*100, ann=(nav**(252/len(rs))-1)*100, dd=dd*100,
                wr=sum(1 for x in rs if x>0)/len(rs)*100, avg=statistics.mean(rs)*100,
                tr=tr, n=len(rs), worst=min(rs)*100, rs=rs, ds=ds)

def boot(rs, n=2000, seed=42):
    random.seed(seed); k = len(rs); out = []
    for _ in range(n):
        nav = 1.0
        for _ in range(k): nav *= (1+rs[random.randrange(k)])
        out.append(nav-1)
    out.sort()
    return out[int(n*0.05)], out[int(n*0.50)]

CODES = ["513310","513780","520700","159570","520500","513090","513120",
         "159509","513520","159612","513180","159937"]
NAMES = {"513310":"中韩半导体","513780":"港股创新药景顺","520700":"港股通创新药万家",
         "159570":"港股通创新药汇添富","520500":"恒生创新药华泰柏瑞","513090":"香港证券易方达",
         "513120":"港股创新药广发","159509":"纳指科技景顺","513520":"日经华夏",
         "159612":"标普500国泰","513180":"恒生科技华夏","159937":"黄金博时"}

print("=== 12 只 T+0 ETF 网格回测（1分钟严格触格，格距1.2%，446天）===\n")
print(f"{'代码':<7}{'名称':<20}{'累计%':>9}{'年化%':>8}{'回撤%':>8}{'日均bp':>8}{'日均笔':>7}{'胜日率':>7}{'5%分位%':>9}")
res = []
for c in CODES:
    r = run(c, 1.2)
    if not r:
        print(f"{c:<7}{NAMES[c]:<20} 无数据"); continue
    lo, med = boot(r["rs"])
    res.append((r["ann"], c, r, lo))
    flag = "✅" if lo > 0 else "❌"
    print(f"{c:<7}{NAMES[c][:18]:<20}{r['nav']:>8.1f}%{r['ann']:>7.1f}%{r['dd']:>7.2f}%"
          f"{r['avg']:>8.1f}{r['tr']/r['n']:>7.1f}{r['wr']:>6.0f}%{lo*100:>8.1f} {flag}")

print("\n=== 按年化排序 ===")
for ann, c, r, lo in sorted(res, reverse=True):
    print(f"  {c} {NAMES[c]:<18} 年化{ann:+6.1f}%  回撤{r['dd']:6.2f}%  5%分位{lo*100:+6.1f}%  {'✅' if lo>0 else '❌'}")
