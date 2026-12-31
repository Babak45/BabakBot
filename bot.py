



        
import ccxt
import pandas as pd
import json
import os
import time

POSITIONS_FILE = 'positions.json'
LOG_FILE = 'log.csv'
MAX_POSITIONS = 3
SL_PCT = 0.015
TP_PCT = 0.04
TRAIL_START = 0.01
TRAIL_DIST = 0.01

symbols = [
    'BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'XRP/USDT', 'DOGE/USDT',
    'ADA/USDT', 'AVAX/USDT', 'LINK/USDT', 'SUI/USDT', 'NEAR/USDT',
    'APT/USDT', 'DOT/USDT', 'LTC/USDT', 'BCH/USDT', 'UNI/USDT',
    'PEPE/USDT', 'SHIB/USDT', 'FET/USDT', 'RENDER/USDT', 'INJ/USDT'
]

def load_positions():
    if os.path.exists(POSITIONS_FILE):
        try:
            with open(POSITIONS_FILE, 'r') as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_positions(pos):
    with open(POSITIONS_FILE, 'w') as f:
        json.dump(pos, f, indent=2)

def log_trade(row):
    exists = os.path.exists(LOG_FILE)
    df = pd.DataFrame([row])
    df.to_csv(LOG_FILE, mode='a', header=not exists, index=False)

def calc_rsi(s, period=14):
    d = s.diff()
    up = d.clip(lower=0)
    dn = -d.clip(upper=0)
    ma_up = up.ewm(com=period - 1, adjust=False).mean()
    ma_dn = dn.ewm(com=period - 1, adjust=False).mean()
    rs = ma_up / ma_dn
    return 100 - (100 / (1 + rs))

def main():
    print("--- STARTING BOT RUN ---")
    ex = ccxt.mexc({'enableRateLimit': True})
    positions = load_positions()
    print(f"Current open positions count: {len(positions)}/{MAX_POSITIONS}")

    # بررسی و مدیریت پوزیشن‌های باز
    to_delete = []
    for sym, pos in positions.items():
        try:
            t = ex.fetch_ticker(sym)
            curr = t['last']
            side = pos['side']
            entry = pos['entry']
            peak = pos.get('peak', entry)
            pnl_pct = (curr - entry) / entry if side == 'BUY' else (entry - curr) / entry

            if side == 'BUY' and curr > peak:
                pos['peak'] = curr
                peak = curr
            elif side == 'SELL' and curr < peak:
                pos['peak'] = curr
                peak = curr

            close_reason = None
            if pnl_pct <= -SL_PCT:
                close_reason = 'STOP_LOSS'
            elif pnl_pct >= TP_PCT:
                close_reason = 'TAKE_PROFIT'
            else:
                peak_pnl = (peak - entry) / entry if side == 'BUY' else (entry - peak) / entry
                if peak_pnl >= TRAIL_START:
                    drawback = (peak - curr) / peak if side == 'BUY' else (curr - peak) / peak
                    if drawback >= TRAIL_DIST:
                        close_reason = 'TRAILING_STOP'

            if close_reason:
                print(f"Closing {sym} | Reason: {close_reason} | PnL: {pnl_pct*100:.2f}%")
                log_trade({
                    'time': time.strftime('%Y-%m-%d %H:%M:%S'),
                    'symbol': sym,
                    'side': side,
                    'entry': entry,
                    'exit': curr,
                    'pnl_pct': round(pnl_pct * 100, 2),
                    'reason': close_reason
                })
                to_delete.append(sym)
        except Exception as e:
            print(f"Error managing {sym}: {e}")

    for sym in to_delete:
        del positions[sym]
    save_positions(positions)

    # اسکن بازار و ورود به معاملات جدید
    for sym in symbols:
        if len(positions) >= MAX_POSITIONS:
            print("Max positions limit reached.")
            break
        if sym in positions:
            continue

        try:
            time.sleep(0.3)
            ohlcv = ex.fetch_ohlcv(sym, timeframe='15m', limit=210)
            if not ohlcv or len(ohlcv) < 205:
                continue

            df = pd.DataFrame(ohlcv, columns=['time', 'open', 'high', 'low', 'close', 'vol'])
            close = df['close']

            ema50 = close.ewm(span=50, adjust=False).mean()
            ema200 = close.ewm(span=200, adjust=False).mean()
            rsi = calc_rsi(close, 14)

            c_close = close.iloc[-1]
            c_ema50 = ema50.iloc[-1]
            c_ema200 = ema200.iloc[-1]
            c_rsi = rsi.iloc[-1]
            p_rsi = rsi.iloc[-2]

            sub = df.tail(50)
            low50 = sub['low'].min()
            high50 = sub['high'].max()
            rng = high50 - low50
            pos_pct = ((c_close - low50) / rng * 100) if rng > 0 else 50

            buy_signal = (c_ema50 > c_ema200) and (c_rsi < 50) and (c_rsi > p_rsi) and (pos_pct <= 45)
            sell_signal = (c_ema50 < c_ema200) and (c_rsi > 50) and (c_rsi < p_rsi) and (pos_pct >= 55)

            if buy_signal:
                positions[sym] = {'side': 'BUY', 'entry': c_close, 'peak': c_close, 'time': time.strftime('%Y-%m-%d %H:%M:%S')}
                print(f">>> OPEN BUY: {sym} at {c_close}")
                save_positions(positions)
            elif sell_signal:
                positions[sym] = {'side': 'SELL', 'entry': c_close, 'peak': c_close, 'time': time.strftime('%Y-%m-%d %H:%M:%S')}
                print(f">>> OPEN SELL: {sym} at {c_close}")
                save_positions(positions)

        except Exception as e:
            print(f"Error scanning {sym}: {e}")

    save_positions(positions)
    print("--- BOT RUN FINISHED SUCCESSFULLY ---")

if __name__ == '__main__':
    main()

