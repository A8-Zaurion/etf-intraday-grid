# -*- coding: utf-8 -*-
"""
纳指 ETF 日内均线信号工具（控制台版，无需 tkinter）
策略：5 分钟 K 线，MA5 上穿 MA20 买入，下穿卖出，14:55 强平
下单：必须挂限价单（买一价买入 / 卖一价卖出），不要打市价

启动：双击 启动信号工具.bat
"""
import os, sys, time, csv, json, ssl, ctypes, winsound, datetime, urllib.request

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

CODES = {
    "513300": "纳斯达克ETF华夏",
    "513390": "纳指100ETF博时",
    "159509": "纳指科技ETF景顺",
    "159941": "纳指ETF广发",
}
FAST, SLOW = 5, 20
STOP_PCT = 1.5
CLEAR_HM = "14:55"
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "signals.csv")


def http_get(url, ref=None, enc="utf-8", timeout=10):
    h = {"User-Agent": "Mozilla/5.0"}
    if ref:
        h["Referer"] = ref
    req = urllib.request.Request(url, headers=h)
    return urllib.request.urlopen(req, timeout=timeout, context=CTX).read().decode(enc, "ignore")


def fetch_quote(code):
    pre = "sh" if code.startswith("5") else "sz"
    txt = http_get(f"https://hq.sinajs.cn/list={pre}{code}",
                   ref="https://finance.sina.com.cn", enc="gbk")
    body = txt.split('"')[1]
    if not body:
        return None
    p = body.split(",")
    return {
        "name": p[0], "prev": float(p[2]), "price": float(p[3]),
        "bid1": float(p[11]), "bid_vol": int(p[10]),
        "ask1": float(p[21]), "ask_vol": int(p[20]),
        "time": f"{p[30]} {p[31]}",
    }


def fetch_bars(code):
    secid = ("1." + code) if code.startswith("5") else ("0." + code)
    url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get?"
           f"secid={secid}&klt=5&fqt=1&lmt=120&end=20500101"
           "&fields1=f1,f2,f3,f4,f5&fields2=f51,f52,f53,f54,f55")
    d = json.loads(http_get(url))
    ks = (d.get("data") or {}).get("klines") or []
    now = datetime.datetime.now()
    out = []
    for k in ks:
        p = k.split(",")
        t = datetime.datetime.strptime(p[0], "%Y-%m-%d %H:%M")
        if now >= t + datetime.timedelta(seconds=20):
            out.append({"t": p[0], "o": float(p[1]), "c": float(p[2])})
    return out


def sma(v, n):
    if len(v) < n:
        return None
    return sum(v[-n:]) / n


def msgbox(title, text):
    # MB_ICONWARNING | MB_TOPMOST | MB_SETFOREGROUND
    ctypes.windll.user32.MessageBoxW(0, text, title, 0x30 | 0x40000 | 0x10000)


def beep(kind):
    try:
        if kind == "buy":
            for f in (880, 1100, 1320, 1100):
                winsound.Beep(f, 160)
        else:
            for f in (900, 750, 600):
                winsound.Beep(f, 200)
    except Exception:
        pass


def save(kind, price):
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["时间", "代码", "方向", "挂单价", "现价"])
        w.writerow([datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), CODE, kind, price])


CODE = "513300"
POS = 0
ENTRY = 0.0
LAST_BAR = None
HISTORY = []


def render(q, m5, m20, bars, state_text, act_text, cur_bar):
    os.system("cls")
    chg = (q["price"] / q["prev"] - 1) * 100 if q["prev"] else 0
    spread = (q["ask1"] - q["bid1"]) / q["bid1"] * 10000 if q["bid1"] else 0
    print("=" * 62)
    print("   纳指ETF 日内信号   MA5 / MA20   (5分钟)")
    print("=" * 62)
    print(f"  标的   {CODE}  {q['name']}")
    print(f"  时间   {datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    print()
    print(f"  现价   {q['price']:.3f}    涨跌 {chg:+.2f}%")
    print(f"  买一   {q['bid1']:.3f}  ({q['bid_vol']:>9,})    "
          f"卖一 {q['ask1']:.3f}  ({q['ask_vol']:>9,})   价差 {spread:.1f}bp")
    print(f"  MA5    {m5:.4f}      MA20 {m20:.4f}    差 {(m5-m20)*10000:+.1f}bp")
    print()
    print(f"  状态   {state_text}")
    print(f"  最新   {cur_bar} 收盘")
    print("-" * 62)
    print(f"  操作   {act_text}")
    print("-" * 62)
    print("  最近信号：")
    if not HISTORY:
        print("    （暂无）")
    for line in HISTORY[-5:]:
        print("    " + line)
    print("=" * 62)
    print("  提示：本工具只发信号，不下单。必须用限价单。Ctrl+C 退出")


def loop():
    global POS, ENTRY, LAST_BAR
    while True:
        try:
            q = fetch_quote(CODE)
            bars = fetch_bars(CODE)
            if not q or len(bars) < SLOW + 2:
                time.sleep(10)
                continue

            closes = [b["c"] for b in bars]
            m5, m20 = sma(closes, FAST), sma(closes, SLOW)
            m5p, m20p = sma(closes[:-1], FAST), sma(closes[:-1], SLOW)
            if None in (m5, m20, m5p, m20p):
                time.sleep(10)
                continue

            cur_bar = bars[-1]["t"]
            now_hm = datetime.datetime.now().strftime("%H:%M")
            state = "空仓，等待金叉" if POS == 0 else f"持仓中  成本 {ENTRY:.3f}  浮动 {(q['price']/ENTRY-1)*100:+.2f}%"
            act = "等待"

            if cur_bar != LAST_BAR:
                LAST_BAR = cur_bar
                golden = m5p <= m20p and m5 > m20
                dead = m5p >= m20p and m5 < m20

                if POS == 1:
                    loss = (q["price"] / ENTRY - 1) * 100
                    if loss <= -STOP_PCT:
                        act = f"卖出！触发止损 {loss:.1f}%  挂卖一 {q['ask1']:.3f}"
                        do_sell(q, act)
                    elif now_hm >= CLEAR_HM:
                        act = f"卖出！{CLEAR_HM} 强平  挂卖一 {q['ask1']:.3f}"
                        do_sell(q, act)
                    elif dead:
                        act = f"卖出！MA5 下穿 MA20  挂卖一 {q['ask1']:.3f}"
                        do_sell(q, act)
                    else:
                        act = "继续持有，等死叉"
                else:
                    if now_hm >= CLEAR_HM:
                        act = "已过 14:55，今天不再开新仓"
                    elif golden:
                        act = f"买入！MA5 上穿 MA20  挂买一 {q['bid1']:.3f}"
                        do_buy(q, act)
                    else:
                        act = "等待金叉"
                state = "空仓，等待金叉" if POS == 0 else f"持仓中  成本 {ENTRY:.3f}"

            render(q, m5, m20, bars, state, act, cur_bar)
            time.sleep(15)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            os.system("cls")
            print(f"数据异常：{e}\n10 秒后重试...")
            time.sleep(10)


def do_buy(q, act):
    global POS, ENTRY
    POS = 1
    ENTRY = q["ask1"] if q["ask1"] > 0 else q["price"]
    line = f"[{datetime.datetime.now():%H:%M:%S}] 买入 挂 {q['bid1']:.3f}"
    HISTORY.append(line)
    save("买入", q["bid1"])
    beep("buy")
    msgbox("买入信号",
           f"{CODE} {q['name']}\n\nMA5 上穿 MA20\n\n"
           f"挂单价：{q['bid1']:.3f}（买一价，限价单）\n"
           f"现价：{q['price']:.3f}   卖一：{q['ask1']:.3f}\n\n"
           f"买入后挂卖一价卖出，14:55 前必须清仓")


def do_sell(q, act):
    global POS, ENTRY
    pnl = (q["price"] / ENTRY - 1) * 100 if ENTRY else 0
    POS = 0
    line = f"[{datetime.datetime.now():%H:%M:%S}] 卖出 挂 {q['ask1']:.3f}  {pnl:+.2f}%"
    HISTORY.append(line)
    save("卖出", q["ask1"])
    beep("sell")
    msgbox("卖出信号",
           f"{CODE} {q['name']}\n\n{act}\n\n"
           f"挂单价：{q['ask1']:.3f}（卖一价，限价单）\n"
           f"当前盈亏：{pnl:+.2f}%")


if __name__ == "__main__":
    # 允许命令行指定标的
    if len(sys.argv) > 1 and sys.argv[1] in CODES:
        CODE = sys.argv[1]
    try:
        loop()
    except KeyboardInterrupt:
        print("\n已退出")
