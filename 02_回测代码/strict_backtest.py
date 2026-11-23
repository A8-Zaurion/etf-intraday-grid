# -*- coding: utf-8 -*-
"""
恒生科技 ETF 日内涨速策略 —— 严格成交假设回测
成交模型对齐 chengyun249/t0-etf-intraday-signal-research 的 execution.py：
  1) 信号在 K 线收盘时判定，下一根开盘成交
  2) 跳空穿越止损 -> 按更差的当根开盘价成交
  3) 盘中触及止损 -> 止损价再扣 stop_slip_bp
  4) 同一根 K 线同时触发止损与止盈 -> 止损优先
  5) 收盘强制平仓
成本：左总真实费率 万0.5 = 0.5bp 单边（可用 --cost 调整）
显著性：按交易日聚类 bootstrap 求 90% 净收益下置信界
"""
import urllib.request, urllib.parse, json, ssl, statistics, random, csv, os, sys, itertools

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

TARGETS = ["513180", "513130", "513010", "159740", "513380", "159742", "159741", "513580"]


def fetch(sid, klt="5"):
    q = {"secid": sid, "klt": klt, "fqt": "1", "lmt": "2500", "end": "20500101",
         "fields1": "f1,f2,f3,f4,f5", "fields2": "f51,f52,f53,f54,f55,f56,f57"}
    u = "https://push2his.eastmoney.com/api/qt/stock/kline/get?" + urllib.parse.urlencode(q)
    r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    d = json.loads(urllib.request.urlopen(r, timeout=30, context=CTX).read().decode("utf-8", "ignore"))
    ks = (d.get("data") or {}).get("klines") or []
    out = {}
    for k in ks:
        p = k.split(",")
        # (open, high, low, close, volume)
        out.setdefault(p[0][:10], []).append(
            (float(p[1]), float(p[3]), float(p[4]), float(p[2]), float(p[5])))
    return {d: v for d, v in out.items() if len(v) >= 20}


def load_all():
    data = {}
    for c in TARGETS:
        sid = ("1." + c) if c.startswith("5") else ("0." + c)
        data[c] = fetch(sid)
    return data


def simulate(bars, up_th, dn_th, stop_pct=None, trail_pct=None,
             cost_bp=0.5, stop_slip_bp=1.0):
    """返回 [(收益, 日期索引), ...] 的交易日收益列表；单笔收益按小数计。"""
    n = len(bars)
    if n < 20:
        return []
    O = [b[0] for b in bars]
    H = [b[1] for b in bars]
    L = [b[2] for b in bars]
    C = [b[3] for b in bars]
    R = [0.0] + [(C[i] / C[i - 1] - 1) * 100 for i in range(1, n)]
    cost = cost_bp / 10000.0
    slip = stop_slip_bp / 10000.0

    trades = []
    pos = False
    ep = 0.0
    hw = 0.0
    entry_i = 0

    for i in range(2, n - 1):
        if not pos:
            if R[i] > up_th:
                entry_i = i + 1
                ep = O[entry_i] * (1 + cost)
                hw = ep
                pos = True
            continue

        # --- 持仓中，检查当根 K 线 ---
        if i < entry_i:
            continue
        hw = max(hw, H[i])

        sp = -1.0
        if stop_pct:
            sp = ep * (1 - stop_pct / 100.0)
        if trail_pct:
            sp = max(sp, hw * (1 - trail_pct / 100.0))

        if sp > 0:
            if O[i] <= sp:                              # 跳空穿越，按开盘价（更差）
                trades.append((O[i] * (1 - cost)) / ep - 1)
                pos = False
                continue
            if L[i] <= sp:                              # 盘中触及，止损价再扣滑点
                trades.append((sp * (1 - slip) * (1 - cost)) / ep - 1)
                pos = False
                continue

        if R[i] < -dn_th:                               # 信号出场，下一根开盘
            px = O[i + 1] if i + 1 < n else C[i]
            trades.append((px * (1 - cost)) / ep - 1)
            pos = False
            continue

    if pos:
        trades.append((C[-1] * (1 - cost)) / ep - 1)
    return trades


def cluster_bootstrap(day_trades, n_boot=2000, seed=42):
    """按交易日整块重采样，返回单笔平均收益分布的 5%/50%/95% 分位（单位 bp）"""
    random.seed(seed)
    days = list(day_trades.keys())
    if len(days) < 5:
        return None
    means = []
    for _ in range(n_boot):
        pick = [random.choice(days) for _ in days]
        pool = []
        for d in pick:
            pool.extend(day_trades[d])
        if pool:
            means.append(statistics.mean(pool) * 10000)
    means.sort()
    k = len(means)
    return means[int(k * 0.05)], means[int(k * 0.5)], means[int(k * 0.95)]


def run(data, up_th, dn_th, stop_pct=None, trail_pct=None, cost_bp=0.5):
    day_trades = {}
    all_tr = []
    for code, dmap in data.items():
        for d in sorted(dmap):
            tr = simulate(dmap[d], up_th, dn_th, stop_pct, trail_pct, cost_bp)
            if tr:
                day_trades.setdefault(d, []).extend(tr)
                all_tr.extend(tr)
    return all_tr, day_trades


def summarize(all_tr, day_trades):
    if not all_tr:
        return None
    w = [x for x in all_tr if x > 0]
    l = [x for x in all_tr if x <= 0]
    avg_bp = statistics.mean(all_tr) * 10000
    wr = len(w) / len(all_tr) * 100
    pf = (sum(w) / abs(sum(l))) if l and sum(l) != 0 else 9.99
    bs = cluster_bootstrap(day_trades)
    # 等权组合累计（按日）
    nav = 1.0
    for d in sorted(day_trades):
        r = statistics.mean(day_trades[d])
        nav *= (1 + r)
    return dict(n=len(all_tr), avg_bp=avg_bp, wr=wr, pf=pf,
                cum=(nav - 1) * 100, bs=bs,
                avg_win=(statistics.mean(w) * 10000 if w else 0),
                avg_loss=(statistics.mean(l) * 10000 if l else 0))


def main():
    print("拉取数据...")
    data = load_all()
    for c, d in data.items():
        print(f"  {c}: {len(d)} 天 / {sum(len(v) for v in d.values())} 根5min")
    days = sorted(set().union(*[set(v) for v in data.values()]))
    print(f"交易日 {len(days)} 天: {days[0]} ~ {days[-1]}\n")

    cost = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
    print(f"成本口径: {cost}bp 单边（双边 {cost*2}bp），止损额外滑点 1bp\n")

    print(f"{'参数':<28}{'笔数':>6}{'胜率':>7}{'均笔bp':>9}{'盈亏比':>7}{'累计%':>9}{'90%下界':>10}{'判定':>8}")
    rows = []
    for up in [0.4, 0.5, 0.6, 0.7, 0.8]:
        tr, dt = run(data, up, up, cost_bp=cost)
        s = summarize(tr, dt)
        if not s:
            continue
        lo = s["bs"][0] if s["bs"] else float("nan")
        verdict = "🟢 通过" if (s["bs"] and lo > 0) else "🔴 未通过"
        print(f"{'涨速'+str(up)+'% 无止损':<28}{s['n']:>6}{s['wr']:>6.0f}%{s['avg_bp']:>9.2f}"
              f"{s['pf']:>7.2f}{s['cum']:>8.2f}%{lo:>9.2f}{verdict:>8}")
        rows.append(("无止损", up, None, None, s))

    for up, sp in itertools.product([0.5, 0.6, 0.7], [1.0, 1.5, 2.0]):
        tr, dt = run(data, up, up, stop_pct=sp, cost_bp=cost)
        s = summarize(tr, dt)
        if not s:
            continue
        lo = s["bs"][0] if s["bs"] else float("nan")
        verdict = "🟢 通过" if (s["bs"] and lo > 0) else "🔴 未通过"
        print(f"{'涨速'+str(up)+'% 硬止损'+str(sp)+'%':<28}{s['n']:>6}{s['wr']:>6.0f}%{s['avg_bp']:>9.2f}"
              f"{s['pf']:>7.2f}{s['cum']:>8.2f}%{lo:>9.2f}{verdict:>8}")
        rows.append(("硬止损", up, sp, None, s))

    for up, tp in itertools.product([0.5, 0.6, 0.7], [1.0, 1.5]):
        tr, dt = run(data, up, up, trail_pct=tp, cost_bp=cost)
        s = summarize(tr, dt)
        if not s:
            continue
        lo = s["bs"][0] if s["bs"] else float("nan")
        verdict = "🟢 通过" if (s["bs"] and lo > 0) else "🔴 未通过"
        print(f"{'涨速'+str(up)+'% 移动止损'+str(tp)+'%':<28}{s['n']:>6}{s['wr']:>6.0f}%{s['avg_bp']:>9.2f}"
              f"{s['pf']:>7.2f}{s['cum']:>8.2f}%{lo:>9.2f}{verdict:>8}")
        rows.append(("移动止损", up, None, tp, s))

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "..", "03_回测结果", "strict_backtest.csv")
    out = os.path.normpath(out)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["止损类型", "入场阈值%", "硬止损%", "移动止损%", "笔数", "胜率%",
                    "均笔净收益bp", "盈亏比", "组合累计%", "bootstrap90下界bp", "bootstrap中位bp"])
        for kind, up, sp, tp, s in rows:
            w.writerow([kind, up, sp, tp, s["n"], round(s["wr"], 1), round(s["avg_bp"], 2),
                        round(s["pf"], 2), round(s["cum"], 2),
                        round(s["bs"][0], 2) if s["bs"] else "", round(s["bs"][1], 2) if s["bs"] else ""])
    print(f"\n结果已保存: {out}")


if __name__ == "__main__":
    main()
