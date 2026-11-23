# -*- coding: utf-8 -*-
"""1 分钟严格网格回测：每根只走一个方向，禁止同根内低买高卖"""
import csv, os, statistics, collections
RES = r"C:/Users/44924/Desktop/ETF日内研究/03_回测结果"
CAPITAL = 100000.0
COST = 0.5/10000

def load1m(c):
    d = collections.defaultdict(list)
    with open(os.path.join(RES, f"bars1m_{c}.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            d[r["date"][:8]].append((r["date"], float(r["open"]), float(r["high"]),
                                     float(r["low"]), float(r["close"])))
    for k in d: d[k].sort()
    return d

def grid_day(bars, step_pct, max_units=5, stop_loss=None):
    """
    1 分钟逐根处理。每根内：
      1) 若同时跨上下格 -> 只按"先买后卖"（不利顺序）处理一次，且只处理最近一格
      2) 否则单向处理
    这样不会凭空造出一根 K 线内的往返利润。
    """
    n = len(bars)
    if n < 10: return 0.0, 0
    base = bars[0][1]
    if base <= 0: return 0.0, 0
    step = base * step_pct / 100.0
    unit = CAPITAL / max_units
    shares = 2 * unit * (1 - COST) / base
    cash = CAPITAL - 2 * unit
    trades = 0

    for i in range(1, n):
        o, h, l, cl = bars[i][1], bars[i][2], bars[i][3], bars[i][4]
        # 熔断
        if stop_loss and (cash + shares*l)/CAPITAL - 1 <= -stop_loss:
            cash += shares * l * (1 - COST); shares = 0; trades += 1
            break

        lvl_hi = int((h - base) / step)
        lvl_lo = int((l - base) / step)
        acts = []
        # 下方格位（买入）：从当前持仓格位往下
        for lvl in range(0, lvl_lo - 1, -1):
            acts.append(("B", lvl))
        # 上方格位（卖出）
        for lvl in range(0, lvl_hi + 1):
            acts.append(("S", lvl))

        if not acts: continue
        # 同根双向 -> 只保留不利顺序的第一笔（保守）
        has_b = any(a[0] == "B" for a in acts)
        has_s = any(a[0] == "S" for a in acts)
        if has_b and has_s:
            acts = [acts[0]]   # 先买，后面的卖不认（避免虚构往返）

        for side, lvl in acts:
            px = base + lvl * step
            tgt = max(0, min(max_units, 2 - lvl))
            cur = shares * px / unit
            if side == "B" and tgt > cur + 0.01:
                amt = min((tgt - cur) * unit, cash)
                sh = amt / px
                cash -= amt; shares += sh * (1 - COST); trades += 1
            elif side == "S" and tgt < cur - 0.01:
                ss = min((cur - tgt) * unit / px, shares)
                cash += ss * px * (1 - COST); shares -= ss; trades += 1

    if shares > 0:
        cash += shares * bars[-1][4] * (1 - COST); trades += 1
    return cash / CAPITAL - 1, trades

def run(code, step, stop_loss=None):
    dat = load1m(code)
    per = {}
    tr = 0
    for d in sorted(dat):
        r, t = grid_day(dat[d], step, stop_loss=stop_loss)
        per[d] = r; tr += t
    ds = sorted(per); rs = [per[d] for d in ds]
    nav = 1.0; cum = 1.0; peak = 1.0; dd = 0
    for r in rs:
        nav *= (1+r); cum *= (1+r); peak = max(peak, cum); dd = min(dd, cum/peak-1)
    return dict(nav=(nav-1)*100, ann=(nav**(252/len(rs))-1)*100, dd=dd*100,
                wr=sum(1 for x in rs if x>0)/len(rs)*100, avg=statistics.mean(rs)*10000,
                tr=tr, n=len(rs), worst=min(rs)*100, best=max(rs)*100, rs=rs, ds=ds)

print("=== 1分钟严格网格（159509, 每根单方向）===")
print(f"{'格距':<8}{'累计%':>9}{'年化%':>8}{'回撤%':>8}{'日均笔':>8}{'日均bp':>9}{'胜日率':>8}{'最差日%':>9}")
for st in [0.5,0.6,0.7,0.8,1.0,1.2]:
    r = run("159509", st)
    print(f"{str(st)+'%':<8}{r['nav']:>8.1f}%{r['ann']:>7.1f}%{r['dd']:>7.2f}%{r['tr']/r['n']:>8.1f}{r['avg']:>9.1f}{r['wr']:>7.0f}%{r['worst']:>8.2f}%")
