import ccxt, pandas as pd, json, os, time
from datetime import datetime, timezone

SYMBOLS = ["BTC/USDT","ETH/USDT","SOL/USDT","XRP/USDT","ADA/USDT","NEAR/USDT","APT/USDT","UNI/USDT","ICP/USDT","FET/USDT","INJ/USDT","SUI/USDT","SEI/USDT","TIA/USDT","AR/USDT","ALGO/USDT","AAVE/USDT","ATOM/USDT","OP/USDT","SAND/USDT"]
TIMEFRAME="15m"; MAX_POS=3
SL_P=0.015; TP_P=0.04; TRAIL_START=0.01; TRAIL_DIST=0.01
RSI_BUY=45; RSI_SELL=55
STATE="positions.json"; LOG="log.csv"

def rsi(s,p=14):
    d=s.diff(); up=d.clip(lower=0); dn=-d.clip(upper=0)import ccxt, pandas as pd, json, os, time
from datetime import datetime, timezone

SYMBOLS = ["BTC/USDT","ETH/USDT","SOL/USDT","XRP/USDT","ADA/USDT","NEAR/USDT","APT/USDT","UNI/USDT","ICP/USDT","FET/USDT","INJ/USDT","SUI/USDT","SEI/USDT","TIA/USDT","AR/USDT","ALGO/USDT","AAVE/USDT","ATOM/USDT","OP/USDT","SAND/USDT"]
# استراتژی v2 اصلاح‌شده: فیبوناچی روی ۵۰ کندل به‌جای ۱۰۰، RSI نسبت به ۵۰
TIMEFRAME="15m"; MAX_POS=3
SL_P=0.015; TP_P=0.04; TRAIL_START=0.01; TRAIL_DIST=0.01
STATE="positions.json"; LOG="log.csv"

def rsi(s,p=14):
    d=s.diff(); up=d.clip(lower=0); dn=-d.clip(upper=0)
    rs=up.rolling(p).mean()/dn.rolling(p).mean()
    return 100-100/(1+rs)

def load():
    if os.path.exists(STATE):
        try: return json.load(open(STATE))
        except: return []
    return []
def save(pos):
    json.dump(pos,open(STATE,"w"),indent=2)
def log(msg):
    line=f"{datetime.now(timezone.utc).isoformat()},{msg}\n"
    with open(LOG,"a") as f: f.write(line)
    print(line.strip())

ex=ccxt.mexc({"enableRateLimit":True})
pos=load()
# بررسی پوزیشن‌های باز: SL/TP/تریلینگ
still=[]
for p in pos:
    try:
        t=ex.fetch_ticker(p["symbol"]); price=t["last"]
    except Exception:
        still.append(p); continue
    entry=p["entry"]; side=p["side"]
    pnl=(price-entry)/entry if side=="BUY" else (entry-price)/entry
    if side=="BUY": p["highest"]=max(p.get("highest",entry),price)
    else: p["lowest"]=min(p.get("lowest",entry),price)
    sl=entry*(1-SL_P) if side=="BUY" else entry*(1+SL_P)
    tp=entry*(1+TP_P) if side=="BUY" else entry*(1-TP_P)
    if side=="BUY" and p["highest"]>entry*(1+TRAIL_START): sl=max(sl,p["highest"]*(1-TRAIL_DIST))
    if side=="SELL" and p["lowest"]<entry*(1-TRAIL_START): sl=min(sl,p["lowest"]*(1+TRAIL_DIST))
    closed=False
    if side=="BUY" and price<=sl: log(f"CLOSE SL {p['symbol']} BUY entry={entry} price={price} pnl%={pnl*100:.2f}"); closed=True
    if side=="SELL" and price>=sl: log(f"CLOSE SL {p['symbol']} SELL entry={entry} price={price} pnl%={pnl*100:.2f}"); closed=True
    if side=="BUY" and price>=tp: log(f"CLOSE TP {p['symbol']} BUY entry={entry} price={price} pnl%={pnl*100:.2f}"); closed=True
    if side=="SELL" and price<=tp: log(f"CLOSE TP {p['symbol']} SELL entry={entry} price={price} pnl%={pnl*100:.2f}"); closed=True
    if not closed: still.append(p)
pos=still
log(f"SCAN open={len(pos)}")

if len(pos)<MAX_POS:
    held={p["symbol"] for p in pos}
    for sym in SYMBOLS:
        if len(pos)>=MAX_POS: break
        if sym in held: continue
        try:
            o=ex.fetch_ohlcv(sym,TIMEFRAME,limit=250)
            if len(o)<210: continue
            df=pd.DataFrame(o,columns=["t","o","h","l","c","v"])
            df["ema50"]=df["c"].ewm(span=50,adjust=False).mean()
            df["ema200"]=df["c"].ewm(span=200,adjust=False).mean()
            df["rsi"]=rsi(df["c"])
            last=df.iloc[-1]; prev=df.iloc[-2]
            # فیبوناچی اصلاحی روی ۵۰ کندل اخیر: موقعیت قیمت در رنج
            hi=df["h"].tail(50).max(); lo=df["l"].tail(50).min(); rng=hi-lo
            if rng<=0: continue
            pos_pct=(last.c-lo)/rng*100  # 0=کف رنج ، 100=سقف رنج
            trend_up = last.ema50>last.ema200
            # BUY: روند صعودی + RSI زیر ۵۰ و در حال برگشت بالا + قیمت در نیمه پایین رنج (پولبک)
            # SELL: روند نزولی + RSI بالای ۵۰ و در حال برگشت پایین + قیمت در نیمه بالای رنج (پولبک)
            buy_ok  = trend_up     and last.rsi<50 and last.rsi>prev.rsi and pos_pct<=45
            sell_ok = (not trend_up) and last.rsi>50 and last.rsi<prev.rsi and pos_pct>=55
            if buy_ok or sell_ok:
                side="BUY" if buy_ok else "SELL"
                pos.append({"symbol":sym,"side":side,"entry":float(last.c),"highest":float(last.c),"lowest":float(last.c),"time":datetime.now(timezone.utc).isoformat()})
                log(f"OPEN {side} {sym} price={last.c:.6f} rsi={last.rsi:.1f} pos%={pos_pct:.0f}")
        except Exception as e:
            log(f"ERR {sym} {e}")
        time.sleep(0.3)

save(pos)
log(f"DONE open={len(pos)}")

    
