# -*- coding: utf-8 -*-
"""
日内网格实盘信号工具（513520 日经 ETF 华夏）

策略：以当日开盘价为轴，上下各 5 格，格距 1.5%
     初始持仓 2/5，每跌一格买 1 份，每涨一格卖 1 份，14:55 强制清仓

回测（446 天，1 分钟数据）：年化 +31.1%，最大回撤 -3.99%，日均 2.3 笔
全市场 T+0 扫描（267 只）后选出：两年分年度均通过检验，8 个季度全正

用法：python grid_tool.py [代码]
      双击 启动网格工具.bat
"""
import sys
import os
import time
import urllib.request
import ctypes
import datetime

# ---------------- 配置 ----------------
CODE = "513520"
STEP_PCT = 1.5      # 格距 %
MAX_UNITS = 5       # 总份数
INIT_UNITS = 2      # 初始持仓份数
CAPITAL = 10000.0   # 本金
CLEAR_TIME = "14:55"
REFRESH = 5


# ---------------- 行情 ----------------
def _sina_symbol(code):
    if code.startswith("5") or code.startswith("6"):
        return "sh" + code
    return "sz" + code


def fetch_quote(code):
    url = "https://hq.sinajs.cn/list=" + _sina_symbol(code)
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://finance.sina.com.cn",
    })
    try:
        raw = urllib.request.urlopen(req, timeout=8).read().decode("gbk", "ignore")
    except Exception:
        return None
    if '"' not in raw:
        return None
    body = raw.split('"')[1]
    if not body:
        return None
    p = body.split(",")
    if len(p) < 32:
        return None
    try:
        return {
            "name": p[0], "open": float(p[1]), "prev_close": float(p[2]),
            "price": float(p[3]), "high": float(p[4]), "low": float(p[5]),
            "bid1": float(p[6]), "ask1": float(p[7]),
            "volume": float(p[8]), "amount": float(p[9]),
            "date": p[30], "time": p[31],
        }
    except (ValueError, IndexError):
        return None


# ---------------- 网格 ----------------
def grid_step(open_px, step_pct=STEP_PCT):
    return open_px * step_pct / 100.0


def build_grid(open_px, step_pct=STEP_PCT, max_units=MAX_UNITS,
               init_units=INIT_UNITS, capital=CAPITAL):
    step = grid_step(open_px, step_pct)
    unit_cash = capital / max_units
    out = []
    for lvl in range(-max_units, max_units + 1):
        px = open_px + lvl * step
        if px <= 0:
            continue
        tgt = max(0, min(max_units, init_units - lvl))
        out.append({"level": lvl, "price": round(px, 3),
                    "units": tgt, "cash": unit_cash})
    return out


def current_level(open_px, price, step_pct=STEP_PCT):
    return int((price - open_px) / grid_step(open_px, step_pct))


def target_units(level, max_units=MAX_UNITS, init_units=INIT_UNITS):
    return max(0, min(max_units, init_units - level))


# ---------------- 提醒 ----------------
def beep(times=3):
    try:
        import winsound
        for _ in range(times):
            winsound.Beep(1200, 180)
            time.sleep(0.08)
    except Exception:
        pass


def popup(title, msg):
    try:
        ctypes.windll.user32.MessageBoxW(0, msg, title, 0x00001000 | 0x00000040)
    except Exception:
        pass


def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")


# ---------------- 显示 ----------------
def render(q, grid, open_px, state, log):
    now = datetime.datetime.now().strftime("%H:%M:%S")
    lvl = current_level(open_px, q["price"])
    tgt = target_units(lvl)
    step = grid_step(open_px)
    held = state["units"]

    # 当日收益估算（未考虑逐格买卖的盈亏，仅按持仓市值近似）
    nav = (1 - held / MAX_UNITS) + (held / MAX_UNITS) * (q["price"] / open_px)
    day_pnl = (nav - 1) * 100

    clear_screen()
    print("=" * 64)
    print(f"  日内网格   {CODE} {q['name']}   格距 {STEP_PCT}%   {MAX_UNITS}份")
    print("=" * 64)
    print(f"  时间 {now}       开盘 {open_px:.3f}   昨收 {q['prev_close']:.3f}")
    print(f"  现价 {q['price']:.3f}  ({q['price']/q['prev_close']*100-100:+.2f}%)"
          f"   高 {q['high']:.3f}  低 {q['low']:.3f}")
    print(f"  买一 {q['bid1']:.3f}   卖一 {q['ask1']:.3f}"
          f"   价差 {(q['ask1']-q['bid1'])/q['bid1']*10000:.1f}bp")
    print(f"  格位 {lvl:+d}     目标持仓 {tgt}/{MAX_UNITS}份   已确认持仓 {held}/{MAX_UNITS}份")
    print("-" * 64)

    gap = tgt - held
    if gap > 0:
        print(f"  >>> 买入 {gap} 份   挂限价 {q['bid1']:.3f}（买一价）")
    elif gap < 0:
        print(f"  >>> 卖出 {-gap} 份   挂限价 {q['ask1']:.3f}（卖一价）")
    else:
        up_px = open_px + (lvl + 1) * step
        dn_px = open_px + (lvl - 1) * step
        print(f"  >>> 不动  涨到 {up_px:.3f} 卖1份 / 跌到 {dn_px:.3f} 买1份")
    print("-" * 64)

    print(f"  {'格':>4}{'挂单价':>9}{'目标':>6}   动作")
    for g in grid:
        lv, px, u = g["level"], g["price"], g["units"]
        if u > held:
            act = f"买 {u - held} 份"
        elif u < held:
            act = f"卖 {held - u} 份"
        else:
            act = "—"
        marks = []
        if lv == 0:
            marks.append("开盘")
        if lv == lvl:
            marks.append("当前")
        mark = ("  ←" + "/".join(marks)) if marks else ""
        star = "  ★" if (u != held and lv == lvl) else ""
        print(f"  {lv:>+4}{px:>9.3f}{u:>6}  {act}{mark}{star}")

    print("-" * 64)
    print(f"  当日估算 {day_pnl:+.2f}%   剩余时间到 {CLEAR_TIME} 强平")
    if log:
        for line in log[-3:]:
            print(f"    {line}")
    print("=" * 64)
    print("  Ctrl+C 退出")


def main():
    global CODE
    if len(sys.argv) > 1:
        CODE = sys.argv[1].strip()

    print(f"连接行情... {CODE}")
    q = fetch_quote(CODE)
    if not q:
        print("行情获取失败，检查网络或代码")
        input("按回车退出")
        return
    if q["open"] <= 0:
        print(f"未开盘（{q['date']} {q['time']}）。9:30 开盘后重新运行。")
        input("按回车退出")
        return

    open_px = q["open"]
    grid = build_grid(open_px)

    # 先让用户确认持仓
    print("=" * 60)
    print(f"  {CODE} {q['name']}")
    print(f"  开盘价 {open_px:.3f}   格距 {STEP_PCT}% = {grid_step(open_px):.3f} 元")
    print(f"  共 {MAX_UNITS} 份，每份约 {CAPITAL/MAX_UNITS:.0f} 元")
    print(f"  策略要求：开盘先买入 {INIT_UNITS} 份建仓")
    print("=" * 60)
    ans = input(f"\n已经买入 {INIT_UNITS} 份了吗？(y=已建仓 / n=还没买，按0份开始) > ").strip().lower()
    held = INIT_UNITS if ans != "n" else 0
    if held == 0:
        print(f"注意：从 0 份开始，第一次跌破格位时会一次性买入 {INIT_UNITS} 份")

    state = {"units": held}
    log = [f"{datetime.datetime.now().strftime('%H:%M:%S')} 起始 {held}/{MAX_UNITS} 份，开盘 {open_px:.3f}"]

    last_lvl = None
    cleared = False

    try:
        while True:
            q = fetch_quote(CODE)
            if q is None:
                time.sleep(REFRESH)
                continue

            now = datetime.datetime.now()
            if now.strftime("%H:%M") >= CLEAR_TIME and not cleared:
                cleared = True
                beep(4)
                log.append(f"{now.strftime('%H:%M:%S')} ⏰ 到 {CLEAR_TIME}，请全部清仓")
                popup("清仓提醒",
                      f"{CODE} {q['name']}\n\n现在 {now.strftime('%H:%M')}，"
                      f"网格策略要求收盘前清仓。\n当前持仓 {state['units']}/{MAX_UNITS} 份。")

            lvl = current_level(open_px, q["price"])
            tgt = target_units(lvl)

            if tgt != state["units"] and lvl != last_lvl and not cleared:
                last_lvl = lvl
                gap = tgt - state["units"]
                if gap > 0:
                    popup("网格·买入",
                          f"{CODE} {q['name']}\n现价 {q['price']:.3f}，跌破格位 {lvl}\n\n"
                          f"挂限价买单 {q['bid1']:.3f}\n买入 {gap} 份（约 {gap*CAPITAL/MAX_UNITS:.0f} 元）")
                    log.append(f"{now.strftime('%H:%M:%S')} 买{gap}份 @ {q['price']:.3f}")
                else:
                    popup("网格·卖出",
                          f"{CODE} {q['name']}\n现价 {q['price']:.3f}，涨过格位 {lvl}\n\n"
                          f"挂限价卖单 {q['ask1']:.3f}\n卖出 {-gap} 份")
                    log.append(f"{now.strftime('%H:%M:%S')} 卖{-gap}份 @ {q['price']:.3f}")
                beep(3)
                state["units"] = tgt

            render(q, grid, open_px, state, log)
            time.sleep(REFRESH)

    except KeyboardInterrupt:
        nav = (1 - state["units"]/MAX_UNITS) + (state["units"]/MAX_UNITS)*(q["price"]/open_px)
        print(f"\n\n已退出。当日估算 {(nav-1)*100:+.2f}%，持仓 {state['units']}/{MAX_UNITS} 份")
        leftover = state["units"]
        if leftover > 0:
            print(f"⚠ 还有 {leftover} 份未平仓，收盘前记得清掉")


if __name__ == "__main__":
    main()
