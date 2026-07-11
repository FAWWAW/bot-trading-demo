"""
╔══════════════════════════════════════════════════════════════╗
║     LESSUGAR FUTURES PRO V5 — BINANCE TESTNET DEMO         ║
║     REAL API ORDER  |  Pairs: BTC ETH SOL XAU              ║
║     Timeframe: 5m  |  Strategy: Multi-Confluence Scoring   ║
╚══════════════════════════════════════════════════════════════╝
"""

import os, sys, time, json, re, requests, hmac, hashlib, urllib.parse
import pandas as pd
import pandas_ta as ta
from datetime import datetime, date, timedelta
from colorama import init, Fore, Style

init(autoreset=True)
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

# ══════════════════════════════════════════════════════════════
#  KONFIGURASI API TESTNET  ← ISI DI SINI!
# ══════════════════════════════════════════════════════════════
TESTNET_API_KEY    = "YPJqkwb8iYmvwRIrsrMt4zijQv0i9z7RSUJ0QCsTWm9dJ6F171h3NaGHhlIKVbfj"       # Ganti!
TESTNET_API_SECRET = "sFqlImuHcKAc1vxdzQgf9zt6xTQXMuRfQTJfn4YVpHSGTbwWdFwjZSfvxQJfARwT"    # Ganti!
TESTNET_BASE_URL   = "https://testnet.binancefuture.com"

# ══════════════════════════════════════════════════════════════
#  KONFIGURASI GLOBAL
# ══════════════════════════════════════════════════════════════
CFG = {
    "timeframe":          "5m",
    "candle_limit":       350,

    # Risk Management (dihitung berdasarkan saldo testnet riil)
    "leverage":           10,
    "risk_per_trade":     0.01,        # 1% saldo per trade
    "max_position_pct":   0.3,         # Max 30% saldo per posisi
    "max_open_positions": 4,
    "daily_loss_limit":   0.05,
    "max_consec_losses":  3,
    "cooldown_minutes":   30,

    # SL / TP / Trailing
    "sl_atr_mult":        1.5,
    "tp_rr":              2.5,
    "trailing_enabled":   True,
    "trailing_atr_mult":  1.0,

    # Indikator
    "ema_fast":    9,
    "ema_mid":     21,
    "ema_slow":    55,
    "ema_trend":   200,
    "rsi_period":  14,
    "rsi_ob":      68,
    "rsi_os":      32,
    "macd_fast":   12,
    "macd_slow":   26,
    "macd_signal": 9,
    "bb_period":   20,
    "atr_period":  14,
    "vol_ma_period": 20,
    "stoch_k":     14,
    "stoch_ob":    80,
    "stoch_os":    20,

    "min_score_entry": 4,

    "log_dir":       "lessugar_logs",
    "refresh_sec":   20,
}

# ── Definisi Pair ─────────────────────────────────────────────
PAIRS = {
    "BTCUSDT":  {"name": "Bitcoin",  "emoji": "₿",  "price_fmt": ",.2f", "decimals": 2},
    "ETHUSDT":  {"name": "Ethereum", "emoji": "Ξ",  "price_fmt": ",.2f", "decimals": 2},
    "SOLUSDT":  {"name": "Solana",   "emoji": "◎",  "price_fmt": ",.3f", "decimals": 3},
    "XAUUSDT":  {"name": "Gold/XAU", "emoji": "Au", "price_fmt": ",.2f", "decimals": 2},
}

# ══════════════════════════════════════════════════════════════
#  UTILITAS TAMPILAN (sama seperti sebelumnya)
# ══════════════════════════════════════════════════════════════
W = 65
def _strip(s): return re.sub(r'\x1b\[[0-9;]*m', '', s)
def box_top(c=Fore.CYAN):   print(c + Style.BRIGHT + "╔" + "═"*(W-2) + "╗")
def box_bot(c=Fore.CYAN):   print(c + Style.BRIGHT + "╚" + "═"*(W-2) + "╝")
def box_div(c=Fore.CYAN):   print(c + "╠" + "═"*(W-2) + "╣")
def box_thin(c=Fore.CYAN):  print(c + "╟" + "─"*(W-2) + "╢")
def box_row(text, c=Fore.WHITE):
    raw = _strip(text)
    pad = max(W - 2 - len(raw), 0)
    print(Fore.CYAN + "║ " + c + text + " "*pad + Fore.CYAN + "║")
def pbar(value, max_val=10, width=14, fill="█", empty="░"):
    filled = int(min(max(value/max_val, 0), 1.0) * width)
    return fill*filled + empty*(width-filled)
def score_color(s, threshold):
    if s >= threshold:     return Fore.GREEN
    if s >= threshold*0.7: return Fore.YELLOW
    return Fore.WHITE


# ══════════════════════════════════════════════════════════════
#  KELAS API BINANCE TESTNET
# ══════════════════════════════════════════════════════════════
class BinanceTestnetAPI:
    def __init__(self, api_key, api_secret, base_url=TESTNET_BASE_URL):
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url

    def _sign(self, params):
        query = urllib.parse.urlencode(params)
        signature = hmac.new(
            self.api_secret.encode('utf-8'),
            query.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        params['signature'] = signature
        return params

    def _request(self, method, endpoint, params=None, signed=False):
        url = self.base_url + endpoint
        headers = {'X-MBX-APIKEY': self.api_key}
        if signed:
            if params is None:
                params = {}
            params['timestamp'] = int(time.time() * 1000)
            params = self._sign(params)
        if method == "GET":
            resp = requests.get(url, params=params, headers=headers, timeout=10)
        else:
            resp = requests.post(url, params=params, headers=headers, timeout=10)
        data = resp.json()
        if resp.status_code != 200:
            raise Exception(f"API Error: {data}")
        return data

    # ── Account ──
    def get_account(self):
        return self._request("GET", "/fapi/v2/account", signed=True)

    def get_balance(self, asset="USDT"):
        acc = self.get_account()
        for a in acc['assets']:
            if a['asset'] == asset:
                return float(a['walletBalance'])
        return 0.0

    # ── Leverage ──
    def set_leverage(self, symbol, leverage):
        return self._request("POST", "/fapi/v1/leverage",
                             params={"symbol": symbol, "leverage": leverage}, signed=True)

    # ── Open Orders ──
    def get_open_orders(self, symbol=None):
        params = {"symbol": symbol} if symbol else {}
        return self._request("GET", "/fapi/v1/openOrders", params=params, signed=True)

    def cancel_all_orders(self, symbol):
        return self._request("DELETE", "/fapi/v1/allOpenOrders",
                             params={"symbol": symbol}, signed=True)

    # ── Place Order ──
    def place_order(self, symbol, side, order_type, quantity, price=None,
                    stop_price=None, reduce_only=False, time_in_force="GTC"):
        params = {
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "quantity": round(quantity, 3),
            "reduceOnly": str(reduce_only).lower(),
            "timeInForce": time_in_force,
        }
        if price is not None:
            params["price"] = round(price, 2)
        if stop_price is not None:
            params["stopPrice"] = round(stop_price, 2)
        return self._request("POST", "/fapi/v1/order", params=params, signed=True)

    # ── Cancel Order ──
    def cancel_order(self, symbol, order_id):
        return self._request("DELETE", "/fapi/v1/order",
                             params={"symbol": symbol, "orderId": order_id}, signed=True)

    # ── Positions ──
    def get_positions(self, symbol=None):
        acc = self.get_account()
        positions = []
        for pos in acc['positions']:
            qty = float(pos['positionAmt'])
            if qty != 0:
                if symbol is None or pos['symbol'] == symbol:
                    positions.append({
                        "symbol": pos['symbol'],
                        "side": "LONG" if qty > 0 else "SHORT",
                        "quantity": abs(qty),
                        "entry_price": float(pos['entryPrice']),
                        "mark_price": float(pos['markPrice']),
                        "unrealized_pnl": float(pos['unRealizedProfit']),
                    })
        return positions


# ══════════════════════════════════════════════════════════════
#  BOT UTAMA (Testnet Edition)
# ══════════════════════════════════════════════════════════════
class LessugarFuturesProV5:

    def __init__(self):
        os.makedirs(CFG["log_dir"], exist_ok=True)

        # ── Init API ──
        self.api = BinanceTestnetAPI(TESTNET_API_KEY, TESTNET_API_SECRET)
        print(Fore.YELLOW + "🔑 Mengecek koneksi Testnet...")
        try:
            bal = self.api.get_balance()
            print(Fore.GREEN + f"   ✅ Koneksi berhasil! Saldo Testnet: ${bal:.2f} USDT")
        except Exception as e:
            print(Fore.RED + f"   ❌ Gagal konek ke Testnet: {e}")
            print(Fore.RED + "   Periksa API Key / Secret atau koneksi internet.")
            sys.exit(1)

        # ── State lokal (sinkron dengan exchange) ──
        self.balance = self.api.get_balance()
        self.peak_balance = self.balance
        self.balance_today = self.balance

        # State per pair (untuk tracking di dashboard)
        self.local_positions: dict[str, dict] = {}
        self.order_ids: dict[str, list] = {}  # untuk tracking order SL/TP

        # Risk management global
        self.consec_losses   = 0
        self.cooldown_until  = None
        self.daily_loss_date = date.today()
        self.daily_loss_usd  = 0.0

        # Statistik global
        self.total_trades  = 0
        self.win_trades    = 0
        self.total_pnl     = 0.0
        self.max_drawdown  = 0.0

        self.pair_stats: dict[str, dict] = {
            sym: {"trades": 0, "wins": 0, "pnl": 0.0} for sym in PAIRS
        }

        self.market_data: dict[str, dict] = {}
        self.pair_scores: dict[str, dict] = {}

        # Riwayat trade
        self.trades_file = os.path.join(CFG["log_dir"], "trades_testnet.json")
        self.trades: list = self._load_trades()

        # F&G
        self.fng = {"value": 50, "label": "Neutral"}
        self.fng_last_update = datetime.min

        # ── Set leverage untuk semua pair ──
        for sym in PAIRS:
            try:
                self.api.set_leverage(sym, CFG["leverage"])
            except Exception as e:
                print(Fore.RED + f"  ⚠ Gagal set leverage {sym}: {e}")

    # ── Persist ──
    def _load_trades(self):
        try:
            with open(self.trades_file) as f:
                return json.load(f)
        except Exception:
            return []

    def _save_trade(self, entry: dict):
        self.trades.append(entry)
        with open(self.trades_file, "w") as f:
            json.dump(self.trades, f, indent=2)

    # ── Fetch Data ──
    def fetch_ohlcv(self, symbol: str) -> pd.DataFrame:
        url = (
            f"https://fapi.binance.com/fapi/v1/klines"
            f"?symbol={symbol}&interval={CFG['timeframe']}"
            f"&limit={CFG['candle_limit']}"
        )
        r = requests.get(url, timeout=12)
        raw = r.json()
        if isinstance(raw, dict) and raw.get("code"):
            raise ValueError(f"Binance error {symbol}: {raw.get('msg')}")
        df = pd.DataFrame(raw, columns=[
            "ts", "open", "high", "low", "close", "volume",
            "close_time", "qav", "trades", "tbv", "tqv", "ignore"
        ])
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        return df

    def fetch_fng(self):
        try:
            r = requests.get("https://api.alternative.me/fng/?limit=1", timeout=8)
            d = r.json()["data"][0]
            self.fng = {"value": int(d["value"]), "label": d["value_classification"]}
        except Exception:
            pass

    # ── Indikator (sama seperti V4) ──
    def compute_indicators(self, df: pd.DataFrame) -> dict:
        c = CFG
        df["EMA9"]   = ta.ema(df["close"], length=c["ema_fast"])
        df["EMA21"]  = ta.ema(df["close"], length=c["ema_mid"])
        df["EMA55"]  = ta.ema(df["close"], length=c["ema_slow"])
        df["EMA200"] = ta.ema(df["close"], length=c["ema_trend"])
        df["RSI"]    = ta.rsi(df["close"], length=c["rsi_period"])
        df["VOL_MA"] = ta.sma(df["volume"], length=c["vol_ma_period"])

        macd_df   = ta.macd(df["close"], fast=c["macd_fast"], slow=c["macd_slow"], signal=c["macd_signal"])
        macd_col  = next((col for col in macd_df.columns if col.startswith("MACD_")), None)
        macds_col = next((col for col in macd_df.columns if col.startswith("MACDs_")), None)
        macdh_col = next((col for col in macd_df.columns if col.startswith("MACDh_")), None)
        df["MACD"]      = macd_df[macd_col]  if macd_col  else float("nan")
        df["MACD_SIG"]  = macd_df[macds_col] if macds_col else float("nan")
        df["MACD_HIST"] = macd_df[macdh_col] if macdh_col else float("nan")

        bb_df   = ta.bbands(df["close"], length=c["bb_period"])
        bbu_col = next((col for col in bb_df.columns if col.startswith("BBU_")), None)
        bbm_col = next((col for col in bb_df.columns if col.startswith("BBM_")), None)
        bbl_col = next((col for col in bb_df.columns if col.startswith("BBL_")), None)
        df["BBU"] = bb_df[bbu_col] if bbu_col else float("nan")
        df["BBM"] = bb_df[bbm_col] if bbm_col else float("nan")
        df["BBL"] = bb_df[bbl_col] if bbl_col else float("nan")
        df["ATR"] = ta.atr(df["high"], df["low"], df["close"], length=c["atr_period"])

        stoch = ta.stochrsi(df["close"], length=c["stoch_k"])
        if stoch is not None and not stoch.empty:
            sk_col = next((col for col in stoch.columns if "STOCHRSIk" in col), None)
            sd_col = next((col for col in stoch.columns if "STOCHRSId" in col), None)
            df["STOCH_K"] = stoch[sk_col] if sk_col else float("nan")
            df["STOCH_D"] = stoch[sd_col] if sd_col else float("nan")
        else:
            df["STOCH_K"] = df["STOCH_D"] = float("nan")

        pivot      = df.iloc[-50:]
        support    = pivot["low"].min()
        resistance = pivot["high"].max()

        rec = df.iloc[-100:]
        hi  = rec["high"].max()
        lo  = rec["low"].min()
        rng = hi - lo
        fibo = {"382": hi - 0.382 * rng, "500": hi - 0.500 * rng, "618": hi - 0.618 * rng}

        last = df.iloc[-1]
        prev = df.iloc[-2]
        body  = abs(float(last["close"]) - float(last["open"]))
        wick  = float(last["high"]) - float(last["low"])
        doji  = body < wick * 0.1
        hammer = (float(last["close"]) > float(last["open"])) and (float(last["open"]) - float(last["low"])) > body * 2
        shooting = (float(last["close"]) < float(last["open"])) and (float(last["high"]) - float(last["open"])) > body * 2
        bull_engulf = (float(prev["close"]) < float(prev["open"])) and (float(last["close"]) > float(last["open"])) and (float(last["close"]) > float(prev["open"])) and (float(last["open"]) < float(prev["close"]))
        bear_engulf = (float(prev["close"]) > float(prev["open"])) and (float(last["close"]) < float(last["open"])) and (float(last["close"]) < float(prev["open"])) and (float(last["open"]) > float(prev["close"]))
        macd_cross_up = float(prev["MACD"]) < float(prev["MACD_SIG"]) and float(last["MACD"]) >= float(last["MACD_SIG"])
        macd_cross_dn = float(prev["MACD"]) > float(prev["MACD_SIG"]) and float(last["MACD"]) <= float(last["MACD_SIG"])

        return {
            "price": float(last["close"]), "open": float(last["open"]),
            "high": float(last["high"]), "low": float(last["low"]),
            "volume": float(last["volume"]), "vol_ma": float(last["VOL_MA"]),
            "rsi": float(last["RSI"]),
            "ema9": float(last["EMA9"]), "ema21": float(last["EMA21"]),
            "ema55": float(last["EMA55"]), "ema200": float(last["EMA200"]),
            "macd": float(last["MACD"]), "macd_sig": float(last["MACD_SIG"]),
            "macd_hist": float(last["MACD_HIST"]),
            "macd_cross_up": macd_cross_up, "macd_cross_dn": macd_cross_dn,
            "bbu": float(last["BBU"]), "bbm": float(last["BBM"]), "bbl": float(last["BBL"]),
            "atr": float(last["ATR"]),
            "stoch_k": float(last["STOCH_K"]), "stoch_d": float(last["STOCH_D"]),
            "support": float(support), "resistance": float(resistance),
            "fibo": fibo,
            "vol_spike": float(last["volume"]) > float(last["VOL_MA"]) * 1.5,
            "candle_bull": float(last["close"]) > float(last["open"]),
            "doji": doji, "hammer": hammer, "shooting_star": shooting,
            "bull_engulf": bull_engulf, "bear_engulf": bear_engulf,
        }

    # ── Scoring (sama) ──
    def score_entry(self, d: dict, fng_val: int) -> dict:
        c = CFG
        ls = ss = 0.0
        lr = []; sr = []
        price = d["price"]

        if d["ema9"] > d["ema21"] > d["ema55"] and price > d["ema200"]:
            ls += 2; lr.append("✔ EMA Stack Bullish + Harga > EMA200")
        elif price > d["ema200"]:
            ls += 1; lr.append("✔ Harga > EMA200")
        if d["ema9"] < d["ema21"] < d["ema55"] and price < d["ema200"]:
            ss += 2; sr.append("✔ EMA Stack Bearish + Harga < EMA200")
        elif price < d["ema200"]:
            ss += 1; sr.append("✔ Harga < EMA200")

        if d["rsi"] < c["rsi_os"]:
            ls += 2; lr.append(f"✔ RSI Oversold ({d['rsi']:.1f})")
        elif d["rsi"] < 50: ls += 0.5
        if d["rsi"] > c["rsi_ob"]:
            ss += 2; sr.append(f"✔ RSI Overbought ({d['rsi']:.1f})")
        elif d["rsi"] > 50: ss += 0.5

        if d["macd_cross_up"]:
            ls += 2; lr.append("✔ MACD Golden Cross ↑")
        elif d["macd"] > d["macd_sig"] and d["macd_hist"] > 0:
            ls += 1; lr.append("✔ MACD Bullish")
        if d["macd_cross_dn"]:
            ss += 2; sr.append("✔ MACD Death Cross ↓")
        elif d["macd"] < d["macd_sig"] and d["macd_hist"] < 0:
            ss += 1; sr.append("✔ MACD Bearish")

        if d["stoch_k"] < c["stoch_os"] and d["stoch_k"] > d["stoch_d"]:
            ls += 1.5; lr.append(f"✔ StochRSI Oversold Cross ({d['stoch_k']:.0f})")
        elif d["stoch_k"] < c["stoch_os"]: ls += 0.5
        if d["stoch_k"] > c["stoch_ob"] and d["stoch_k"] < d["stoch_d"]:
            ss += 1.5; sr.append(f"✔ StochRSI Overbought Cross ({d['stoch_k']:.0f})")
        elif d["stoch_k"] > c["stoch_ob"]: ss += 0.5

        if price <= d["bbl"]:
            ls += 1.5; lr.append("✔ Harga di bawah BB Lower")
        elif price <= d["bbm"]: ls += 0.5
        if price >= d["bbu"]:
            ss += 1.5; sr.append("✔ Harga di atas BB Upper")
        elif price >= d["bbm"]: ss += 0.5

        if d["vol_spike"]:
            if d["candle_bull"]:
                ls += 1; lr.append("✔ Volume Spike + Candle Bullish")
            else:
                ss += 1; sr.append("✔ Volume Spike + Candle Bearish")

        if d["hammer"] or d["bull_engulf"]:
            ls += 1.5; lr.append(f"✔ Pola {'Hammer' if d['hammer'] else 'Bull Engulfing'}")
        if d["shooting_star"] or d["bear_engulf"]:
            ss += 1.5; sr.append(f"✔ Pola {'Shooting Star' if d['shooting_star'] else 'Bear Engulfing'}")

        near_fibo = any(abs(price - v) < d["atr"] * 0.5 for v in d["fibo"].values())
        if near_fibo: ls += 1; lr.append("✔ Zona Fibonacci")

        if fng_val <= 25: ls += 1; lr.append(f"✔ F&G Extreme Fear ({fng_val})")
        if fng_val >= 75: ss += 1; sr.append(f"✔ F&G Extreme Greed ({fng_val})")

        if abs(price - d["support"]) < d["atr"] * 0.8:
            ls += 1; lr.append("✔ Dekat Support")
        if abs(price - d["resistance"]) < d["atr"] * 0.8:
            ss += 1; sr.append("✔ Dekat Resistance")

        return {
            "long_score": round(min(ls, 10), 1),
            "short_score": round(min(ss, 10), 1),
            "long_reasons": lr,
            "short_reasons": sr,
        }

    # ── Risk Management ──
    def open_position_count(self) -> int:
        try:
            return len(self.api.get_positions())
        except Exception:
            return len(self.local_positions)

    def is_trading_allowed(self) -> tuple[bool, str]:
        if date.today() != self.daily_loss_date:
            self.daily_loss_date = date.today()
            self.daily_loss_usd = 0.0
            self.balance_today = self.balance

        if self.cooldown_until and datetime.now() < self.cooldown_until:
            rem = int((self.cooldown_until - datetime.now()).total_seconds() / 60)
            return False, f"⏳ Cooldown {rem}m"

        if self.daily_loss_usd / max(self.balance_today, 1) >= CFG["daily_loss_limit"]:
            return False, "🛑 Daily Loss Limit"

        if self.open_position_count() >= CFG["max_open_positions"]:
            return False, f"📊 Max {CFG['max_open_positions']} posisi terbuka"

        if self.balance <= 1.0:
            return False, "💀 Modal habis"

        return True, "OK"

    # ── Sync Balance & Positions dari Exchange ──
    def sync_account(self):
        try:
            self.balance = self.api.get_balance()
            if self.balance > self.peak_balance:
                self.peak_balance = self.balance
            dd = (self.peak_balance - self.balance) / self.peak_balance
            if dd > self.max_drawdown:
                self.max_drawdown = dd

            # Ambil posisi terbuka
            positions = self.api.get_positions()
            self.local_positions = {p["symbol"]: p for p in positions}
            return positions
        except Exception as e:
            print(Fore.RED + f"  ⚠ Sync account error: {e}")
            return []

    # ── Entry (kirim order ke Testnet) ──
    def enter_position(self, symbol: str, side: str, price: float,
                       atr: float, reasons: list, score: float):
        # Cek apakah sudah ada posisi untuk symbol ini
        existing = [p for p in self.api.get_positions() if p["symbol"] == symbol]
        if existing:
            return

        sl_dist = atr * CFG["sl_atr_mult"]
        tp_dist = sl_dist * CFG["tp_rr"]

        if side == "LONG":
            sl = price - sl_dist
            tp = price + tp_dist
            order_side = "BUY"
        else:
            sl = price + sl_dist
            tp = price - tp_dist
            order_side = "SELL"

        # Hitung quantity berdasarkan risk
        risk_usdt = self.balance * CFG["risk_per_trade"]
        sl_pct = sl_dist / price
        pos_usdt = min(risk_usdt / sl_pct, self.balance * CFG["max_position_pct"])
        qty = pos_usdt / price

        # Set leverage (ulangi untuk jaga-jaga)
        try:
            self.api.set_leverage(symbol, CFG["leverage"])
        except Exception:
            pass

        # 1. Place MARKET order entry
        try:
            entry_order = self.api.place_order(
                symbol=symbol,
                side=order_side,
                order_type="MARKET",
                quantity=qty,
                time_in_force="GTC"
            )
            print(Fore.GREEN + f"  ✅ ENTRY {side} {symbol} @ {price:.2f} | Qty: {qty:.4f}")
        except Exception as e:
            print(Fore.RED + f"  ❌ Gagal entry {symbol}: {e}")
            return

        # 2. Place STOP LOSS (Stop Market)
        try:
            sl_order = self.api.place_order(
                symbol=symbol,
                side="SELL" if side == "LONG" else "BUY",
                order_type="STOP_MARKET",
                quantity=qty,
                stop_price=sl,
                reduce_only=True,
                time_in_force="GTC"
            )
            print(Fore.YELLOW + f"     SL @ {sl:.2f} (order id: {sl_order['orderId']})")
        except Exception as e:
            print(Fore.RED + f"  ❌ Gagal pasang SL {symbol}: {e}")

        # 3. Place TAKE PROFIT (Take Profit Market)
        try:
            tp_order = self.api.place_order(
                symbol=symbol,
                side="SELL" if side == "LONG" else "BUY",
                order_type="TAKE_PROFIT_MARKET",
                quantity=qty,
                stop_price=tp,
                reduce_only=True,
                time_in_force="GTC"
            )
            print(Fore.GREEN + f"     TP @ {tp:.2f} (order id: {tp_order['orderId']})")
        except Exception as e:
            print(Fore.RED + f"  ❌ Gagal pasang TP {symbol}: {e}")

        # Simpan ke log
        self._save_trade({
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": "ENTRY", "side": side, "symbol": symbol,
            "price": price, "sl": sl, "tp": tp,
            "pos_usdt": pos_usdt, "qty": qty,
            "score": score, "leverage": CFG["leverage"],
            "reasons": reasons, "balance": round(self.balance, 4),
        })

    # ── Exit (tutup posisi via Market) ──
    def exit_position(self, symbol: str, price: float, reason: str):
        positions = self.api.get_positions(symbol=symbol)
        if not positions:
            return
        pos = positions[0]
        side = pos["side"]
        qty = pos["quantity"]

        # Cancel semua order terbuka untuk symbol ini (SL/TP)
        try:
            self.api.cancel_all_orders(symbol)
        except Exception:
            pass

        # Tutup posisi dengan market order berlawanan
        close_side = "SELL" if side == "LONG" else "BUY"
        try:
            close_order = self.api.place_order(
                symbol=symbol,
                side=close_side,
                order_type="MARKET",
                quantity=qty,
                reduce_only=True,
                time_in_force="GOC"  # Good-until-cancelled
            )
            print(Fore.MAGENTA + f"  🚪 CLOSE {side} {symbol} @ {price:.2f} | {reason}")
        except Exception as e:
            print(Fore.RED + f"  ❌ Gagal close {symbol}: {e}")
            return

        # Update statistik lokal (ambil PnL dari posisi yang ditutup)
        pnl = pos.get("unrealized_pnl", 0.0)
        self.total_pnl += pnl
        self.total_trades += 1
        self.pair_stats[symbol]["trades"] += 1
        self.pair_stats[symbol]["pnl"] += pnl

        if pnl > 0:
            self.win_trades += 1
            self.pair_stats[symbol]["wins"] += 1
            self.consec_losses = 0
        else:
            self.consec_losses += 1
            self.daily_loss_usd += abs(pnl)
            if self.consec_losses >= CFG["max_consec_losses"]:
                self.cooldown_until = datetime.now() + timedelta(minutes=CFG["cooldown_minutes"])

        self._save_trade({
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": "EXIT", "side": side, "symbol": symbol,
            "price": price, "pnl_usdt": round(pnl, 4),
            "pnl_pct": round((pnl / (pos["entry_price"] * qty)) * 100, 2),
            "reason": reason,
            "balance": round(self.balance, 4),
        })

    # ── Dashboard ──
    def print_dashboard(self, allowed: bool, allowed_msg: str):
        os.system("cls" if os.name == "nt" else "clear")
        c = CFG
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        wr = self.win_trades / max(self.total_trades, 1) * 100
        pnl_c = Fore.GREEN if self.total_pnl >= 0 else Fore.RED
        bal_c = Fore.GREEN if self.balance >= 10000 else Fore.RED  # testnet modal awal 10000

        box_top(Fore.CYAN)
        box_row(f"  🚀 LESSUGAR FUTURES PRO V5  ·  TESTNET DEMO  ·  {CFG['timeframe']}", Fore.CYAN + Style.BRIGHT)
        box_row(f"  {now}  ·  Lev: {CFG['leverage']}x  ·  RR: 1:{CFG['tp_rr']}  ·  Risk/trade: {CFG['risk_per_trade']*100:.0f}%", Fore.WHITE)
        box_div()

        box_row(f"  💰 AKUN TESTNET", Fore.YELLOW + Style.BRIGHT)
        box_row(f"  Saldo    : {bal_c + Style.BRIGHT}${self.balance:.4f}  "
                f"{Fore.WHITE}(Awal: $10000.00)")
        box_row(f"  Total PnL: {pnl_c}{self.total_pnl:+.4f} USDT  "
                f"{Fore.WHITE}WR: {Fore.CYAN}{wr:.0f}%  "
                f"{Fore.WHITE}({self.win_trades}W / {self.total_trades - self.win_trades}L / {self.total_trades}T)")
        box_row(f"  Max DD   : {Fore.RED}{self.max_drawdown*100:.2f}%  "
                f"{Fore.WHITE}Loss Streak: {Fore.RED}{self.consec_losses}x  "
                f"{Fore.WHITE}Posisi Buka: {Fore.CYAN}{self.open_position_count()}/{CFG['max_open_positions']}")

        fg = self.fng
        fgc = Fore.RED if fg["value"] < 25 else (Fore.GREEN if fg["value"] > 75 else Fore.YELLOW)
        fgb = pbar(fg["value"], 100, width=18)
        box_row(f"  F&G      : {fgc}{fg['value']}/100 — {fg['label']}  [{fgc}{fgb}{Fore.WHITE}]")

        if not allowed:
            box_row(f"  STATUS   : {Fore.RED + Style.BRIGHT}{allowed_msg}")
        else:
            box_row(f"  STATUS   : {Fore.GREEN}✅ Trading Aktif (Testnet)")
        box_div()

        # ── Per Pair ──
        for symbol, info in PAIRS.items():
            d = self.market_data.get(symbol)
            sc = self.pair_scores.get(symbol)
            ps = self.pair_stats[symbol]
            pos = self.local_positions.get(symbol)

            if d is None:
                box_row(f"  {info['emoji']} {info['name']} ({symbol})  {Fore.RED}⚠ Gagal fetch data")
                box_thin()
                continue

            price = d["price"]
            price_chg = (price - d["open"]) / d["open"] * 100
            pc_c = Fore.GREEN if price_chg >= 0 else Fore.RED
            trend_c = Fore.GREEN if price > d["ema200"] else Fore.RED
            trend_l = "▲" if price > d["ema200"] else "▼"
            rsi_c = Fore.RED if d["rsi"] > c["rsi_ob"] else (Fore.GREEN if d["rsi"] < c["rsi_os"] else Fore.YELLOW)

            fmt = info["price_fmt"]
            box_row(
                f"  {info['emoji']} {Fore.WHITE + Style.BRIGHT}{info['name']:<10}  "
                f"{Fore.YELLOW + Style.BRIGHT}${price:{fmt}}  "
                f"{pc_c}({'+' if price_chg >= 0 else ''}{price_chg:.2f}%)  "
                f"{trend_c}{trend_l}"
            )

            macd_c = Fore.GREEN if d["macd"] > d["macd_sig"] else Fore.RED
            macd_x = (Fore.GREEN + "▲X" if d["macd_cross_up"] else (Fore.RED + "▼X" if d["macd_cross_dn"] else "  "))
            box_row(
                f"  RSI:{rsi_c}{d['rsi']:.0f}{Fore.WHITE}  "
                f"MACD:{macd_c}{d['macd']:.1f}/{d['macd_sig']:.1f}{macd_x}{Fore.WHITE}  "
                f"ATR:{Fore.CYAN}{d['atr']:.2f}{Fore.WHITE}  "
                f"StochK:{Fore.CYAN}{d['stoch_k']:.0f}"
            )

            if sc:
                ls, ss = sc["long_score"], sc["short_score"]
                lc = score_color(ls, c["min_score_entry"])
                sc_c = score_color(ss, c["min_score_entry"])
                lb = pbar(ls, 10, width=10)
                sb = pbar(ss, 10, width=10)
                box_row(
                    f"  L:{lc}{lb}{ls:.1f}{Fore.WHITE}  "
                    f"S:{sc_c}{sb}{ss:.1f}{Fore.WHITE}  "
                    f"Trades:{Fore.CYAN}{ps['trades']}{Fore.WHITE}  "
                    f"PnL:{(Fore.GREEN if ps['pnl']>=0 else Fore.RED)}{ps['pnl']:+.3f}"
                )

            if pos:
                side_c = Fore.GREEN if pos["side"] == "LONG" else Fore.RED
                entry = pos["entry_price"]
                qty = pos["quantity"]
                pnl = pos["unrealized_pnl"]
                pnl_c = Fore.GREEN if pnl >= 0 else Fore.RED
                box_row(
                    f"  {side_c + Style.BRIGHT}▶ {pos['side']}{Fore.WHITE}  "
                    f"Entry:${entry:{fmt}}  Qty:{qty:.4f}  "
                    f"UNR:{pnl_c}{pnl:+.4f}"
                )
            box_thin()

        # ── Recent trades ──
        exits = [t for t in self.trades if t.get("type") == "EXIT"][-5:]
        if exits:
            box_row(f"  📋 5 TRADE TERAKHIR", Fore.YELLOW + Style.BRIGHT)
            for t in exits:
                tc = Fore.GREEN if t.get("pnl_usdt", 0) >= 0 else Fore.RED
                em = "✅" if t.get("pnl_usdt", 0) >= 0 else "❌"
                sym = t.get("symbol", "?")[:7]
                box_row(
                    f"  {em} {sym:<8}{t['side']:<5} "
                    f"{t['time'][-8:]}  "
                    f"{tc}{t.get('pnl_usdt', 0):+.4f} USDT  "
                    f"{Fore.WHITE}{t.get('reason','')[:16]}"
                )
            box_div()

        box_bot(Fore.CYAN)
        print(Fore.BLUE + Style.BRIGHT +
              f"  ⏱  Refresh tiap {CFG['refresh_sec']}s  |  Pairs: {', '.join(PAIRS)}  |  Ctrl+C keluar")

    # ── Main Loop ──
    def run(self):
        print(Fore.CYAN + Style.BRIGHT + "\n  🚀 Memulai LessugarFutures Pro V5 (Testnet)...\n")
        print(Fore.WHITE + f"  Pairs aktif: {', '.join(PAIRS.keys())}")
        print(Fore.WHITE + f"  Saldo awal : ${self.balance:.2f} USDT (Testnet)\n")
        time.sleep(2)

        self.fetch_fng()
        self.fng_last_update = datetime.now()

        while True:
            try:
                if (datetime.now() - self.fng_last_update).total_seconds() > 300:
                    self.fetch_fng()
                    self.fng_last_update = datetime.now()

                # Sync posisi & saldo dari exchange
                self.sync_account()
                allowed, allowed_msg = self.is_trading_allowed()

                # ── Scan semua pair ──
                for symbol in PAIRS:
                    try:
                        df = self.fetch_ohlcv(symbol)
                        d = self.compute_indicators(df)
                        sc = self.score_entry(d, self.fng["value"])

                        self.market_data[symbol] = d
                        self.pair_scores[symbol] = sc

                        price = d["price"]
                        atr = d["atr"]

                        # Cek apakah ada posisi terbuka di exchange
                        pos = self.local_positions.get(symbol)

                        # ── Cek EXIT (jika ada posisi) ──
                        if pos:
                            # Cek apakah SL/TP sudah ke-trigger (posisi hilang)
                            # Karena kita pasang SL/TP di exchange, kita cukup cek posisi.
                            # Jika posisi hilang, artinya sudah tertutup otomatis.
                            # Tapi untuk reversal signal, kita tetap tutup manual.
                            exit_reason = None
                            if sc["short_score"] >= 7 and sc["long_score"] < 3 and pos["side"] == "LONG":
                                exit_reason = "Reversal Signal (Short)"
                            elif sc["long_score"] >= 7 and sc["short_score"] < 3 and pos["side"] == "SHORT":
                                exit_reason = "Reversal Signal (Long)"

                            if exit_reason:
                                self.exit_position(symbol, price, exit_reason)

                        # ── Cek ENTRY ──
                        if not pos and allowed:
                            ls = sc["long_score"]
                            ss = sc["short_score"]
                            min_s = CFG["min_score_entry"]

                            if ls >= min_s and ls > ss:
                                self.enter_position(
                                    symbol, "LONG", price, atr,
                                    sc["long_reasons"], ls
                                )
                            elif ss >= min_s and ss > ls:
                                self.enter_position(
                                    symbol, "SHORT", price, atr,
                                    sc["short_reasons"], ss
                                )

                    except ValueError as e:
                        self.market_data[symbol] = None
                        print(Fore.RED + f"  ⚠ {symbol}: {e}")
                    except Exception as e:
                        self.market_data[symbol] = None
                        print(Fore.RED + f"  ⚠ Error {symbol}: {e}")

                # ── Print dashboard ──
                self.print_dashboard(allowed, allowed_msg)
                sys.stdout.flush()
                time.sleep(CFG["refresh_sec"])

            except KeyboardInterrupt:
                print(Fore.CYAN + "\n\n  Terima kasih! Testnet trading selesai. 🍬")
                wr = self.win_trades / max(self.total_trades, 1) * 100
                print(Fore.WHITE +
                      f"  PnL: {self.total_pnl:+.4f} USDT  |  "
                      f"Trade: {self.total_trades}  |  WR: {wr:.0f}%")
                print(Fore.WHITE + "\n  Per-Pair Summary:")
                for sym, st in self.pair_stats.items():
                    pair_wr = st["wins"] / max(st["trades"], 1) * 100
                    print(f"    {sym:<10} T:{st['trades']}  "
                          f"WR:{pair_wr:.0f}%  "
                          f"PnL:{st['pnl']:+.4f}")
                sys.exit(0)

            except requests.exceptions.RequestException as e:
                print(Fore.RED + f"\n  ⚠ Network error: {e}")
                time.sleep(15)
            except Exception as e:
                print(Fore.RED + f"\n  ⚠ Error global: {e}")
                import traceback; traceback.print_exc()
                time.sleep(5)


# ══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    bot = LessugarFuturesProV5()
    bot.run()
