import yfinance as yf
import pandas as pd
import numpy as np
import ta
import logging
import os
import pickle
import sqlite3
import time
from pathlib import Path
from threading import Lock
from typing import Any, Optional

logger = logging.getLogger(__name__)

# ─── Cache (in-memory + persistent SQLite tier) ──────────────────────────────
# .info is the big offender — 1-3s blocking call hit by multiple agents per run.
# The in-memory tier serves the hot path; the SQLite tier survives process
# restarts so a fresh `uvicorn` doesn't repay the cold-start tax on every ticker.
_CACHE: dict[tuple, tuple[float, Any]] = {}
_CACHE_LOCK = Lock()
_DEFAULT_TTL = 300  # 5 min — same ticker often hit by multiple agents per run
_PERSIST_TTL = 3600  # 1 hour — disk tier is fine being staler (cold-start only)

_CACHE_DB_PATH = Path(
    os.environ.get(
        "YFINANCE_CACHE_DB",
        str(Path(__file__).resolve().parents[2] / "yfinance_cache.db"),
    )
)
_DB_LOCK = Lock()
_DB_CONN: Optional[sqlite3.Connection] = None


def _key_to_str(key: tuple) -> str:
    return "|".join(str(p) for p in key)


def _get_db() -> sqlite3.Connection:
    global _DB_CONN
    if _DB_CONN is None:
        _CACHE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _DB_CONN = sqlite3.connect(
            str(_CACHE_DB_PATH), check_same_thread=False, isolation_level=None
        )
        _DB_CONN.execute(
            "CREATE TABLE IF NOT EXISTS yf_cache "
            "(k TEXT PRIMARY KEY, ts REAL NOT NULL, v BLOB NOT NULL)"
        )
        _DB_CONN.execute("PRAGMA journal_mode=WAL")
    return _DB_CONN


def _disk_get(key: tuple, ttl: float) -> Any:
    try:
        with _DB_LOCK:
            cur = _get_db().execute(
                "SELECT ts, v FROM yf_cache WHERE k = ?", (_key_to_str(key),)
            )
            row = cur.fetchone()
        if row is None:
            return None
        ts, blob = row
        if time.time() - ts > ttl:
            return None
        return pickle.loads(blob)
    except Exception as e:
        logger.debug(f"Disk cache read failed for {key}: {e}")
        return None


def _disk_set(key: tuple, value: Any) -> None:
    try:
        blob = pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)
        with _DB_LOCK:
            _get_db().execute(
                "INSERT OR REPLACE INTO yf_cache (k, ts, v) VALUES (?, ?, ?)",
                (_key_to_str(key), time.time(), blob),
            )
    except Exception as e:
        logger.debug(f"Disk cache write failed for {key}: {e}")


def _cache_get(key: tuple, ttl: float) -> Any:
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit is not None:
            ts, value = hit
            if time.time() - ts <= ttl:
                return value
            _CACHE.pop(key, None)
    # Fall through to disk tier (longer TTL — cold-start savings, not freshness)
    disk_value = _disk_get(key, _PERSIST_TTL)
    if disk_value is not None:
        with _CACHE_LOCK:
            _CACHE[key] = (time.time(), disk_value)
        return disk_value
    return None


def _cache_set(key: tuple, value: Any) -> None:
    with _CACHE_LOCK:
        _CACHE[key] = (time.time(), value)
    _disk_set(key, value)


def clear_yfinance_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()
    try:
        with _DB_LOCK:
            _get_db().execute("DELETE FROM yf_cache")
    except Exception as e:
        logger.debug(f"Disk cache clear failed: {e}")


# Curated sector → peer tickers map. Each list is large-cap leaders in the
# sector, used purely for relative-valuation comparison. yfinance has no
# first-class peer endpoint, so this hardcoded set is the most reliable and
# deterministic approach. Keep ~8 peers per sector so we can always pick 5
# after excluding the target itself.
_SECTOR_PEERS: dict[str, list[str]] = {
    "Technology": [
        "AAPL",
        "MSFT",
        "NVDA",
        "GOOGL",
        "META",
        "AVGO",
        "ORCL",
        "ADBE",
        "CRM",
        "AMD",
    ],
    "Communication Services": [
        "GOOGL",
        "META",
        "NFLX",
        "DIS",
        "VZ",
        "T",
        "TMUS",
        "CMCSA",
    ],
    "Consumer Cyclical": [
        "AMZN",
        "TSLA",
        "HD",
        "MCD",
        "NKE",
        "SBUX",
        "LOW",
        "TJX",
        "BKNG",
    ],
    "Consumer Defensive": [
        "WMT",
        "PG",
        "COST",
        "KO",
        "PEP",
        "PM",
        "MO",
        "MDLZ",
        "CL",
    ],
    "Healthcare": [
        "LLY",
        "UNH",
        "JNJ",
        "ABBV",
        "MRK",
        "PFE",
        "TMO",
        "ABT",
        "DHR",
        "AMGN",
    ],
    "Financial Services": [
        "JPM",
        "BAC",
        "WFC",
        "MS",
        "GS",
        "C",
        "BLK",
        "AXP",
        "SCHW",
        "V",
        "MA",
    ],
    "Industrials": [
        "GE",
        "RTX",
        "HON",
        "UNP",
        "CAT",
        "BA",
        "LMT",
        "DE",
        "UPS",
        "MMM",
    ],
    "Energy": [
        "XOM",
        "CVX",
        "COP",
        "EOG",
        "SLB",
        "PSX",
        "MPC",
        "OXY",
        "PXD",
    ],
    "Basic Materials": [
        "LIN",
        "SHW",
        "FCX",
        "APD",
        "ECL",
        "NEM",
        "DOW",
        "NUE",
    ],
    "Real Estate": [
        "PLD",
        "AMT",
        "EQIX",
        "CCI",
        "PSA",
        "O",
        "WELL",
        "SPG",
    ],
    "Utilities": [
        "NEE",
        "SO",
        "DUK",
        "SRE",
        "AEP",
        "D",
        "EXC",
        "XEL",
    ],
}


class YFinanceClient:
    """Price history, technicals, and basic fundamentals via yfinance."""

    def get_price_history(
        self, ticker: str, period: str = "1y", interval: str = "1d"
    ) -> Optional[pd.DataFrame]:
        key = ("price_history", ticker, period, interval)
        cached = _cache_get(key, _DEFAULT_TTL)
        if cached is not None:
            return cached
        try:
            stock = yf.Ticker(ticker)
            df = stock.history(period=period, interval=interval)
            if df.empty:
                logger.warning(f"No price data for {ticker}")
                return None
            _cache_set(key, df)
            return df
        except Exception as e:
            logger.error(f"yfinance price history error for {ticker}: {e}")
            return None

    def get_stock_info(self, ticker: str) -> dict:
        key = ("stock_info", ticker)
        cached = _cache_get(key, _DEFAULT_TTL)
        if cached is not None:
            return cached
        try:
            stock = yf.Ticker(ticker)
            info = stock.info
            result = info if info else {}
            _cache_set(key, result)
            return result
        except Exception as e:
            logger.error(f"yfinance info error for {ticker}: {e}")
            return {}

    def get_technicals(self, ticker: str) -> dict:
        """Compute RSI, MACD, Bollinger Bands, SMA, support/resistance."""
        key = ("technicals", ticker)
        cached = _cache_get(key, _DEFAULT_TTL)
        if cached is not None:
            return cached
        df = self.get_price_history(ticker, period="1y", interval="1d")
        if df is None or len(df) < 50:
            return {}

        close = df["Close"]
        volume = df["Volume"]

        result = {
            "current_price": float(close.iloc[-1]),
            "price_change_pct": (
                float(((close.iloc[-1] - close.iloc[-2]) / close.iloc[-2]) * 100)
                if len(close) > 1
                else 0.0
            ),
            "volume": float(volume.iloc[-1]),
            "avg_volume": float(volume.tail(20).mean()),
        }

        # RSI
        rsi = ta.momentum.RSIIndicator(close, window=14)
        rsi_val = rsi.rsi().iloc[-1]
        result["rsi_14"] = round(float(rsi_val), 2) if not pd.isna(rsi_val) else None

        # MACD
        macd = ta.trend.MACD(close, window_slow=26, window_fast=12, window_sign=9)
        result["macd_value"] = self._safe_round(macd.macd().iloc[-1])
        result["macd_signal"] = self._safe_round(macd.macd_signal().iloc[-1])
        result["macd_histogram"] = self._safe_round(macd.macd_diff().iloc[-1])

        # Bollinger Bands
        bb = ta.volatility.BollingerBands(close, window=20, window_dev=2)
        result["bollinger_upper"] = self._safe_round(bb.bollinger_hband().iloc[-1])
        result["bollinger_middle"] = self._safe_round(bb.bollinger_mavg().iloc[-1])
        result["bollinger_lower"] = self._safe_round(bb.bollinger_lband().iloc[-1])

        # SMA
        result["sma_50"] = self._safe_round(close.rolling(50).mean().iloc[-1])
        result["sma_200"] = (
            self._safe_round(close.rolling(200).mean().iloc[-1])
            if len(close) >= 200
            else None
        )

        # 52-week high/low
        year_data = df.tail(252)
        result["fifty_two_week_high"] = float(year_data["High"].max())
        result["fifty_two_week_low"] = float(year_data["Low"].min())

        # Support and Resistance (simple pivot-based)
        result["support_levels"] = self._calc_support_resistance(df, "support")
        result["resistance_levels"] = self._calc_support_resistance(df, "resistance")

        _cache_set(key, result)
        return result

    def get_index_data(
        self, symbols: list[str], name_map: dict[str, str] = None
    ) -> list[dict]:
        """Get current data for market indices."""
        results = []
        default_names = {
            "^DJI": "Dow Jones",
            "^GSPC": "S&P 500",
            "^IXIC": "Nasdaq",
            "^RUT": "Russell 2000",
            "^GSPTSE": "S&P/TSX",
            "^HSI": "Hang Seng",
            "^TWII": "TAIEX",
            "^STOXX50E": "STOXX 50",
        }
        names = name_map or default_names
        for sym in symbols:
            try:
                t = yf.Ticker(sym)
                hist = t.history(period="5d")
                if len(hist) >= 2:
                    price = float(hist["Close"].iloc[-1])
                    prev = float(hist["Close"].iloc[-2])
                    change = price - prev
                    change_pct = (change / prev) * 100
                    sparkline = [round(float(v), 2) for v in hist["Close"].tolist()]
                    results.append(
                        {
                            "symbol": sym,
                            "name": names.get(sym, sym),
                            "price": round(price, 2),
                            "change": round(change, 2),
                            "change_pct": round(change_pct, 2),
                            "open": self._safe_round(hist["Open"].iloc[-1]),
                            "high": self._safe_round(hist["High"].iloc[-1]),
                            "low": self._safe_round(hist["Low"].iloc[-1]),
                            "previous_close": round(prev, 2),
                            "sparkline": sparkline,
                        }
                    )
            except Exception as e:
                logger.error(f"Index data error for {sym}: {e}")
        return results

    def get_market_regime(self) -> dict:
        """Lightweight market-regime snapshot: SPY trend + VIX level.

        Used to contextualize per-ticker recommendations. A bullish call in a
        VIX>30 regime deserves a wider stop and lower confidence; a bearish
        call when SPY is above its 50-day SMA may be fighting the tape.

        Cached at 5-min TTL (regime doesn't change intraday in any meaningful way).
        Returns a small dict with strings safe to drop straight into a prompt.
        """
        key = ("market_regime",)
        cached = _cache_get(key, _DEFAULT_TTL)
        if cached is not None:
            return cached

        result = {
            "spy_trend": "unknown",
            "spy_vs_sma50_pct": None,
            "spy_vs_sma200_pct": None,
            "vix_level": None,
            "vix_regime": "unknown",
            "summary": "Market regime data unavailable.",
        }
        try:
            spy_df = self.get_price_history("SPY", period="1y", interval="1d")
            if spy_df is not None and len(spy_df) >= 50:
                close = spy_df["Close"]
                last = float(close.iloc[-1])
                sma50 = float(close.rolling(50).mean().iloc[-1])
                vs_50 = (last - sma50) / sma50 * 100
                result["spy_vs_sma50_pct"] = round(vs_50, 2)
                if len(close) >= 200:
                    sma200 = float(close.rolling(200).mean().iloc[-1])
                    vs_200 = (last - sma200) / sma200 * 100
                    result["spy_vs_sma200_pct"] = round(vs_200, 2)
                    if vs_50 > 0 and vs_200 > 0:
                        result["spy_trend"] = "bullish"
                    elif vs_50 < 0 and vs_200 < 0:
                        result["spy_trend"] = "bearish"
                    else:
                        result["spy_trend"] = "transitional"
                else:
                    result["spy_trend"] = "bullish" if vs_50 > 0 else "bearish"
        except Exception as e:
            logger.debug(f"Regime SPY fetch failed: {e}")

        try:
            vix_df = self.get_price_history("^VIX", period="3mo", interval="1d")
            if vix_df is not None and len(vix_df) >= 1:
                vix = float(vix_df["Close"].iloc[-1])
                result["vix_level"] = round(vix, 2)
                # Standard regime bands used by most equity desks
                if vix < 15:
                    result["vix_regime"] = "calm"
                elif vix < 20:
                    result["vix_regime"] = "normal"
                elif vix < 30:
                    result["vix_regime"] = "elevated"
                else:
                    result["vix_regime"] = "stressed"
        except Exception as e:
            logger.debug(f"Regime VIX fetch failed: {e}")

        # One-line summary for prompts
        spy_t = result["spy_trend"]
        vs50 = result.get("spy_vs_sma50_pct")
        vix_lvl = result.get("vix_level")
        vix_r = result["vix_regime"]
        parts = []
        if spy_t != "unknown":
            tail = f" ({vs50:+.1f}% vs 50d SMA)" if vs50 is not None else ""
            parts.append(f"SPY {spy_t}{tail}")
        if vix_lvl is not None:
            parts.append(f"VIX {vix_lvl:.1f} ({vix_r})")
        if parts:
            result["summary"] = "; ".join(parts)

        _cache_set(key, result)
        return result

    def get_peer_comparison(self, ticker: str) -> dict:
        """Sector-relative valuation snapshot.

        Builds a peer set from the curated sector map, fetches each peer's
        info (using the same cache as get_stock_info, so repeat calls are
        ~free), and computes medians of standard valuation/quality multiples.
        Also computes the target ticker's premium/discount to each median.

        Returns a dict safe to drop into an LLM prompt. If the sector isn't
        in the map or peer data is insufficient, returns a summary indicating
        "unavailable" rather than raising — the caller can ignore it.

        Cached for 1hr (peer-set composition + medians don't move intraday in
        ways that matter for valuation).
        """
        ticker = ticker.upper()
        key = ("peer_comparison", ticker)
        cached = _cache_get(key, 3600)
        if cached is not None:
            return cached

        empty = {
            "sector": None,
            "peers_used": [],
            "medians": {},
            "target_vs_peers": {},
            "summary": "Peer comparison unavailable.",
        }

        target_info = self.get_stock_info(ticker)
        if not target_info:
            _cache_set(key, empty)
            return empty
        sector = target_info.get("sector")
        if not sector or sector not in _SECTOR_PEERS:
            empty["sector"] = sector
            empty["summary"] = (
                f"Peer comparison unavailable (sector '{sector}' not mapped)."
                if sector
                else "Peer comparison unavailable (sector unknown)."
            )
            _cache_set(key, empty)
            return empty

        # Pick up to 5 peers, excluding the target itself
        peer_candidates = [t for t in _SECTOR_PEERS[sector] if t != ticker][:6]

        # Fetch peer infos in parallel (each call is cached, so subsequent
        # analyses are fast). Use a small thread pool — yfinance is blocking I/O.
        from concurrent.futures import ThreadPoolExecutor

        peer_infos: dict[str, dict] = {}
        with ThreadPoolExecutor(max_workers=6) as ex:
            futures = {ex.submit(self.get_stock_info, t): t for t in peer_candidates}
            for fut, t in futures.items():
                try:
                    info = fut.result(timeout=10)
                    if info:
                        peer_infos[t] = info
                except Exception as e:
                    logger.debug(f"Peer fetch failed for {t}: {e}")

        # Metrics: yfinance field name -> nice label
        metric_fields = {
            "trailingPE": "pe",
            "forwardPE": "fwd_pe",
            "priceToBook": "pb",
            "priceToSalesTrailing12Months": "ps",
            "enterpriseToEbitda": "ev_ebitda",
            "returnOnEquity": "roe",  # decimal (e.g., 0.25 = 25%)
        }

        # Derived: FCF yield = freeCashflow / marketCap (decimal)
        def fcf_yield(info: dict) -> Optional[float]:
            fcf = info.get("freeCashflow")
            mc = info.get("marketCap")
            if fcf and mc and mc > 0:
                return fcf / mc
            return None

        import statistics
        import math

        def _bad(v) -> bool:
            return not isinstance(v, (int, float)) or (
                isinstance(v, float) and math.isnan(v)
            )

        medians: dict[str, float] = {}
        stdevs: dict[str, float] = {}
        for yf_field, label in metric_fields.items():
            vals = []
            for info in peer_infos.values():
                v = info.get(yf_field)
                if not _bad(v) and v != 0:
                    # Strip obvious outliers (negative or absurd P/E etc.)
                    if label in ("pe", "fwd_pe", "ps", "pb", "ev_ebitda") and (
                        v < 0 or v > 500
                    ):
                        continue
                    vals.append(float(v))
            if len(vals) >= 3:  # need enough peers for a meaningful median
                medians[label] = round(statistics.median(vals), 2)
                if len(vals) >= 4:
                    try:
                        stdevs[label] = statistics.stdev(vals)
                    except statistics.StatisticsError:
                        pass

        # FCF yield median
        fcf_vals = [fcf_yield(i) for i in peer_infos.values()]
        fcf_vals = [v for v in fcf_vals if v is not None and -0.5 < v < 1.0]
        if len(fcf_vals) >= 3:
            medians["fcf_yield"] = round(statistics.median(fcf_vals), 4)
            if len(fcf_vals) >= 4:
                try:
                    stdevs["fcf_yield"] = statistics.stdev(fcf_vals)
                except statistics.StatisticsError:
                    pass

        # Target's value for each metric
        target_vals: dict[str, Optional[float]] = {}
        for yf_field, label in metric_fields.items():
            v = target_info.get(yf_field)
            target_vals[label] = float(v) if not _bad(v) else None
        target_vals["fcf_yield"] = fcf_yield(target_info)

        # Premium/discount vs median (%); positive = target trades richer (higher
        # multiple) than peers. For yields (ROE, FCF yield) flip the sign so
        # positive still means "better than peers".
        target_vs_peers: dict[str, float] = {}
        target_z_scores: dict[str, float] = {}
        for label, m in medians.items():
            tv = target_vals.get(label)
            if tv is None or m == 0:
                continue
            pct = (tv - m) / m * 100
            target_vs_peers[label] = round(pct, 1)
            sd = stdevs.get(label)
            if sd and sd > 0:
                target_z_scores[label] = round((tv - m) / sd, 2)

        # Build prompt-safe summary
        if not medians:
            empty["sector"] = sector
            empty["peers_used"] = list(peer_infos.keys())
            empty["summary"] = (
                f"Peer comparison unavailable (insufficient peer data in {sector})."
            )
            _cache_set(key, empty)
            return empty

        def fmt(label: str, v: Optional[float]) -> str:
            if v is None:
                return "N/A"
            if label in ("roe", "fcf_yield"):
                return f"{v * 100:.1f}%"
            return f"{v:.1f}"

        lines = [
            f"Sector: {sector} | peers ({len(peer_infos)}): "
            f"{', '.join(peer_infos.keys())}"
        ]
        # Multiples line
        order = ["pe", "fwd_pe", "ps", "pb", "ev_ebitda", "roe", "fcf_yield"]
        nice = {
            "pe": "P/E",
            "fwd_pe": "Fwd P/E",
            "ps": "P/S",
            "pb": "P/B",
            "ev_ebitda": "EV/EBITDA",
            "roe": "ROE",
            "fcf_yield": "FCF yield",
        }
        med_parts = [f"{nice[k]} {fmt(k, medians[k])}" for k in order if k in medians]
        lines.append("Peer medians: " + ", ".join(med_parts))
        tgt_parts = [
            f"{nice[k]} {fmt(k, target_vals[k])}"
            for k in order
            if k in medians and target_vals.get(k) is not None
        ]
        if tgt_parts:
            lines.append(f"{ticker}: " + ", ".join(tgt_parts))
        # Premium/discount summary — only show meaningful gaps (>10%)
        notable: list[str] = []
        for k in order:
            if k not in target_vs_peers:
                continue
            pct = target_vs_peers[k]
            if abs(pct) < 10:
                continue
            sign = "+" if pct > 0 else ""
            # For multiples: positive premium = more expensive; for yields:
            # positive = higher yield (better). Flip framing for yields.
            if k in ("roe", "fcf_yield"):
                direction = "above" if pct > 0 else "below"
                notable.append(f"{nice[k]} {sign}{pct:.0f}% {direction} peers")
            else:
                direction = "premium" if pct > 0 else "discount"
                notable.append(f"{nice[k]} {sign}{pct:.0f}% {direction}")
        if notable:
            lines.append("vs peers: " + "; ".join(notable))

        # Z-score line — show the standout dispersion-adjusted readings
        z_notable: list[str] = []
        for k in order:
            z = target_z_scores.get(k)
            if z is None or abs(z) < 1.0:
                continue
            sign = "+" if z > 0 else ""
            z_notable.append(f"{nice[k]} {sign}{z:.1f}σ")
        if z_notable:
            lines.append("z-score vs peers: " + ", ".join(z_notable))

        result = {
            "sector": sector,
            "peers_used": list(peer_infos.keys()),
            "medians": medians,
            "target_vs_peers": target_vs_peers,
            "target_z_scores": target_z_scores,
            "summary": "\n".join(lines),
        }
        _cache_set(key, result)
        return result

    # ──────────────────────────────────────────────────────────────────
    # Risk/signal extras — insider activity, short interest, range pos,
    # sector rotation. All deterministic, no LLM cost. Cached aggressively.
    # ──────────────────────────────────────────────────────────────────

    def get_risk_signals(self, ticker: str) -> dict:
        """Composite of insider activity, short interest, 52-week range pos.

        These are cheap, free yfinance fields that meaningfully change risk
        framing. Returned as a single dict with a prompt-safe `summary` string
        and structured fields for sanity-check use.

        Cached 1hr — none of these move intraday in meaningful ways.
        """
        ticker = ticker.upper()
        key = ("risk_signals", ticker)
        cached = _cache_get(key, 3600)
        if cached is not None:
            return cached

        result = {
            "insider_buys_90d": None,  # count of insider buys in last 90d
            "insider_sells_90d": None,
            "insider_net_value_90d": None,  # net $ value of insider txns
            "insider_signal": "neutral",  # cluster_buy / cluster_sell / neutral / unknown
            "insider_score": None,  # -100..+100 role-weighted, dollar-scaled
            "insider_top_buy": None,  # {"value": float, "role": str, "name": str}
            "insider_top_sell": None,
            "short_pct_float": None,  # % of float held short
            "days_to_cover": None,
            "short_signal": "neutral",  # high / elevated / normal / unknown
            "squeeze_setup": False,  # high short% + high DTC = classic squeeze
            "pct_of_52w_range": None,  # 0=at 52w low, 100=at 52w high
            "range_position": "unknown",  # near_high / upper / mid / lower / near_low
            "summary": "Risk signals unavailable.",
        }

        info = self.get_stock_info(ticker)
        if not info:
            _cache_set(key, result)
            return result

        # ── 52-week range positioning ────────────────────────────────
        cur = info.get("currentPrice") or info.get("regularMarketPrice")
        hi = info.get("fiftyTwoWeekHigh")
        lo = info.get("fiftyTwoWeekLow")
        if cur and hi and lo and hi > lo:
            pct = (cur - lo) / (hi - lo) * 100
            pct = max(0.0, min(100.0, pct))
            result["pct_of_52w_range"] = round(pct, 1)
            if pct >= 90:
                result["range_position"] = "near_high"
            elif pct >= 70:
                result["range_position"] = "upper"
            elif pct >= 30:
                result["range_position"] = "mid"
            elif pct >= 10:
                result["range_position"] = "lower"
            else:
                result["range_position"] = "near_low"

        # ── Short interest ───────────────────────────────────────────
        # yfinance exposes shortPercentOfFloat as a decimal (0.12 = 12%)
        spf = info.get("shortPercentOfFloat")
        if isinstance(spf, (int, float)) and spf > 0:
            pct = float(spf) * 100
            result["short_pct_float"] = round(pct, 2)
            if pct >= 20:
                result["short_signal"] = "very_high"
            elif pct >= 10:
                result["short_signal"] = "high"
            elif pct >= 5:
                result["short_signal"] = "elevated"
            else:
                result["short_signal"] = "normal"
        dtc = info.get("shortRatio")  # days to cover
        if isinstance(dtc, (int, float)) and dtc > 0:
            result["days_to_cover"] = round(float(dtc), 1)

        # ── Short-interest *change* over 60 days ─────────────────────
        # The level is half the story; the trajectory is the alpha. Append
        # today's reading to a persistent history (1yr disk TTL) and compute
        # the change vs the closest reading ~60 days ago.
        try:
            spf = result["short_pct_float"]
            if spf is not None:
                from datetime import datetime as _dt, timedelta as _td

                hist_key = ("short_interest_history", ticker)
                # 1-year TTL — we only need 60d-90d of points
                history = _disk_get(hist_key, 365 * 24 * 3600) or []
                if not isinstance(history, list):
                    history = []
                today = _dt.utcnow().date().isoformat()

                # Dedupe today's entry (keep latest reading per day)
                history = [h for h in history if h.get("date") != today]
                history.append({"date": today, "short_pct_float": spf})

                # Trim to last 120 days to bound storage
                cutoff = (_dt.utcnow() - _td(days=120)).date().isoformat()
                history = [h for h in history if h.get("date") >= cutoff]
                # Persist directly to disk (bypass the in-memory TTL cache so
                # we don't pollute it with append-only series data)
                _disk_set(hist_key, history)

                # Compute 60d delta: find reading closest to 60 days ago
                target_dt = (_dt.utcnow() - _td(days=60)).date().isoformat()
                older = [h for h in history if h.get("date") <= target_dt]
                if older:
                    # Closest match (largest date ≤ target)
                    baseline = max(older, key=lambda h: h["date"])
                    base_pct = baseline.get("short_pct_float")
                    if isinstance(base_pct, (int, float)):
                        delta = round(spf - base_pct, 2)
                        result["short_pct_change_60d"] = delta
                        result["short_pct_baseline_60d"] = round(base_pct, 2)
                        # Building short interest = bears piling on. Even a
                        # buy here needs to address what the shorts see.
                        if delta >= 5.0:
                            result["short_interest_building"] = True
        except Exception as e:
            logger.debug(f"Short interest history update failed for {ticker}: {e}")

        # Classic squeeze setup: ≥15% short interest + ≥5 days to cover.
        # Means a single bullish catalyst can force a multi-day buy-to-cover
        # cascade. Asymmetric upside; also asymmetric downside if thesis breaks.
        if (
            result["short_pct_float"] is not None
            and result["short_pct_float"] >= 15
            and result["days_to_cover"] is not None
            and result["days_to_cover"] >= 5
        ):
            result["squeeze_setup"] = True

        # ── Insider transactions ─────────────────────────────────────
        # `stock.insider_transactions` is a DataFrame with columns:
        # Insider, Position, Start Date, Transaction, Value, Shares, ...
        # We only care about open-market BUY vs SELL within the last 90d.
        # Round 13: weight by dollar value and role rank — a $5M CEO buy is
        # not the same signal as 5 routine director 10b5-1 sells.
        try:
            from datetime import datetime, timedelta, timezone

            df = yf.Ticker(ticker).insider_transactions
            if df is not None and not df.empty:
                # Normalize column names
                cols = {c.lower(): c for c in df.columns}
                date_col = cols.get("start date") or cols.get("date")
                txn_col = cols.get("transaction") or cols.get("type")
                text_col = cols.get("text")  # yfinance puts "Sale at price..." here
                val_col = cols.get("value")
                pos_col = cols.get("position") or cols.get("insider")

                cutoff = datetime.now(timezone.utc) - timedelta(days=90)
                buys = 0
                sells = 0
                net_value = 0.0
                weighted_score = 0.0  # signed, role-weighted, dollar-scaled
                top_buy = {"value": 0.0, "role": "", "name": ""}
                top_sell = {"value": 0.0, "role": "", "name": ""}

                def _role_weight(position_str: str) -> tuple[float, str]:
                    """Map role title → conviction multiplier and short tag."""
                    p = (position_str or "").lower()
                    if any(t in p for t in ("ceo", "chief executive", "president")):
                        return 2.5, "CEO"
                    if any(t in p for t in ("cfo", "chief financial")):
                        return 2.0, "CFO"
                    if any(t in p for t in ("coo", "cto", "chief")):
                        return 1.5, "C-suite"
                    if "10%" in p or "10 %" in p or "beneficial" in p:
                        return 1.5, "10%-owner"
                    if "officer" in p:
                        return 1.0, "Officer"
                    if "director" in p:
                        return 0.7, "Director"
                    return 0.5, "Other"

                if date_col and (txn_col or text_col):
                    for _, row in df.iterrows():
                        try:
                            d = pd.to_datetime(row[date_col], utc=True)
                            if pd.isna(d) or d < cutoff:
                                continue
                            # yfinance currently leaves Transaction blank for many
                            # tickers; the actual txn verb is in the Text field
                            # ("Sale at price ...", "Purchase at price ...").
                            txn_raw = ""
                            if txn_col and not pd.isna(row[txn_col]):
                                txn_raw = str(row[txn_col])
                            if (
                                not txn_raw.strip()
                                and text_col
                                and not pd.isna(row[text_col])
                            ):
                                txn_raw = str(row[text_col])
                            txn = txn_raw.lower()
                            val = (
                                float(row[val_col])
                                if val_col and not pd.isna(row[val_col])
                                else 0.0
                            )
                            position = (
                                str(row[pos_col])
                                if pos_col and not pd.isna(row[pos_col])
                                else ""
                            )
                            weight, tag = _role_weight(position)
                            insider_name = ""
                            insider_col = cols.get("insider")
                            if insider_col and not pd.isna(row[insider_col]):
                                insider_name = str(row[insider_col])
                            # Open-market only — exclude option exercises, awards
                            if "purchase" in txn or "buy" in txn:
                                buys += 1
                                net_value += val
                                # Sqrt-scale the dollar amount so a $50M trade
                                # doesn't drown out 10 separate $1M trades.
                                weighted_score += weight * (val**0.5)
                                if val > top_buy["value"]:
                                    top_buy = {
                                        "value": val,
                                        "role": tag,
                                        "name": insider_name,
                                    }
                            elif "sale" in txn or "sell" in txn:
                                sells += 1
                                net_value -= val
                                weighted_score -= weight * (val**0.5)
                                if val > top_sell["value"]:
                                    top_sell = {
                                        "value": val,
                                        "role": tag,
                                        "name": insider_name,
                                    }
                        except Exception:
                            continue

                result["insider_buys_90d"] = buys
                result["insider_sells_90d"] = sells
                result["insider_net_value_90d"] = round(net_value, 2)

                # Squash weighted score to -100..+100 via tanh-ish saturation.
                # 50,000 chosen so a single $5M CEO buy (2.5 * sqrt(5e6) ≈ 5,590)
                # maps to ~+11; a $50M CEO buy ≈ +33; sustained C-suite buying
                # across multiple weeks pushes toward ±50; only orchestrated
                # cluster activity ($100M+ weighted) saturates near ±100.
                import math

                score = 100.0 * math.tanh(weighted_score / 50000.0)
                result["insider_score"] = round(score, 1)
                if top_buy["value"] > 0:
                    result["insider_top_buy"] = top_buy
                if top_sell["value"] > 0:
                    result["insider_top_sell"] = top_sell

                # Cluster buy/sell heuristic — now also requires score support
                # so we don't flag cluster_buy when the buys are all $5k token
                # purchases by junior directors.
                if buys >= 3 and buys > sells * 2 and score >= 10:
                    result["insider_signal"] = "cluster_buy"
                elif (
                    sells >= 3
                    and sells > buys * 2
                    and net_value < -1_000_000
                    and score <= -10
                ):
                    result["insider_signal"] = "cluster_sell"
                else:
                    result["insider_signal"] = "neutral"
        except Exception as e:
            logger.debug(f"Insider txn fetch failed for {ticker}: {e}")

        # ── Build prompt-safe summary ────────────────────────────────
        parts = []
        if result["pct_of_52w_range"] is not None:
            parts.append(
                f"{result['range_position'].replace('_', ' ')} of 52w range"
                f" ({result['pct_of_52w_range']:.0f}%)"
            )
        if result["short_pct_float"] is not None:
            sig = result["short_signal"]
            dtc_str = (
                f", {result['days_to_cover']:.1f}d to cover"
                if result["days_to_cover"]
                else ""
            )
            sq = " SQUEEZE-SETUP" if result["squeeze_setup"] else ""
            delta = result.get("short_pct_change_60d")
            delta_str = ""
            if isinstance(delta, (int, float)) and abs(delta) >= 0.5:
                building = " BUILDING" if result.get("short_interest_building") else ""
                delta_str = f", Δ60d {delta:+.1f}pp{building}"
            parts.append(
                f"short interest {result['short_pct_float']:.1f}% of float"
                f" ({sig}{dtc_str}{delta_str}){sq}"
            )
        if result["insider_buys_90d"] is not None:
            ib = result["insider_buys_90d"]
            ise = result["insider_sells_90d"]
            sig = result["insider_signal"]
            nv = result["insider_net_value_90d"] or 0
            nv_str = (
                f", net ${nv/1e6:+.1f}M" if abs(nv) >= 1e6 else f", net ${nv:+,.0f}"
            )
            score = result.get("insider_score")
            score_str = f", score {score:+.0f}" if score is not None else ""
            # Surface the largest C-suite buy/sell to make conviction visible.
            top_str = ""
            tb = result.get("insider_top_buy")
            ts = result.get("insider_top_sell")
            if (
                tb
                and tb["value"] >= 500_000
                and tb["role"] in ("CEO", "CFO", "C-suite")
            ):
                top_str += f"; top BUY {tb['role']} ${tb['value']/1e6:.1f}M"
            if (
                ts
                and ts["value"] >= 1_000_000
                and ts["role"] in ("CEO", "CFO", "C-suite")
            ):
                top_str += f"; top SELL {ts['role']} ${ts['value']/1e6:.1f}M"
            parts.append(
                f"insiders 90d: {ib} buys / {ise} sells ({sig}{nv_str}{score_str}){top_str}"
            )

        if parts:
            result["summary"] = " | ".join(parts)

        _cache_set(key, result)
        return result

    def get_sector_rotation(self, sector: Optional[str]) -> dict:
        """Sector ETF performance vs SPY over 1m and 3m.

        Tells the analyzer whether the ticker is in a leading or lagging
        sector — a bullish single-stock call against a lagging sector
        deserves a haircut. Cached 1hr.
        """
        # Sector → SPDR ETF ticker
        sector_etf = {
            "Technology": "XLK",
            "Communication Services": "XLC",
            "Consumer Cyclical": "XLY",
            "Consumer Defensive": "XLP",
            "Healthcare": "XLV",
            "Financial Services": "XLF",
            "Industrials": "XLI",
            "Energy": "XLE",
            "Basic Materials": "XLB",
            "Real Estate": "XLRE",
            "Utilities": "XLU",
        }
        result = {
            "sector": sector,
            "etf": None,
            "etf_1m_pct": None,
            "etf_3m_pct": None,
            "etf_6m_pct": None,
            "spy_1m_pct": None,
            "spy_3m_pct": None,
            "spy_6m_pct": None,
            "relative_1m_pct": None,  # etf - spy over 1m
            "relative_3m_pct": None,
            "relative_6m_pct": None,
            "rotation_signal": "unknown",  # leading / inline / lagging / rolling_over
            "summary": "Sector rotation unavailable.",
        }
        if not sector or sector not in sector_etf:
            _cache_set(("sector_rotation", sector or ""), result)
            return result

        etf = sector_etf[sector]
        result["etf"] = etf
        key = ("sector_rotation", sector)
        cached = _cache_get(key, 3600)
        if cached is not None:
            return cached

        def pct_change(symbol: str, days: int) -> Optional[float]:
            df = self.get_price_history(symbol, period="1y", interval="1d")
            if df is None or len(df) < days + 1:
                return None
            close = df["Close"]
            last = float(close.iloc[-1])
            past = float(close.iloc[-days - 1])
            if past == 0:
                return None
            return round((last - past) / past * 100, 2)

        result["etf_1m_pct"] = pct_change(etf, 21)
        result["etf_3m_pct"] = pct_change(etf, 63)
        result["etf_6m_pct"] = pct_change(etf, 126)
        result["spy_1m_pct"] = pct_change("SPY", 21)
        result["spy_3m_pct"] = pct_change("SPY", 63)
        result["spy_6m_pct"] = pct_change("SPY", 126)

        if result["etf_3m_pct"] is not None and result["spy_3m_pct"] is not None:
            rel3 = round(result["etf_3m_pct"] - result["spy_3m_pct"], 2)
            result["relative_3m_pct"] = rel3
            rel1 = None
            if result["etf_1m_pct"] is not None and result["spy_1m_pct"] is not None:
                rel1 = round(result["etf_1m_pct"] - result["spy_1m_pct"], 2)
                result["relative_1m_pct"] = rel1
            rel6 = None
            if result["etf_6m_pct"] is not None and result["spy_6m_pct"] is not None:
                rel6 = round(result["etf_6m_pct"] - result["spy_6m_pct"], 2)
                result["relative_6m_pct"] = rel6

            # Rotation label — rolling_over takes priority because it's the
            # acceleration of weakness that catches "good company, dying sector"
            if rel3 <= -3 and rel1 is not None and rel1 <= -2:
                result["rotation_signal"] = "rolling_over"
            elif rel3 >= 3 and (rel6 is None or rel6 >= 0):
                result["rotation_signal"] = "leading"
            elif rel3 <= -3:
                result["rotation_signal"] = "lagging"
            else:
                result["rotation_signal"] = "inline"

            sig = result["rotation_signal"]
            rel1_str = f", 1m: {rel1:+.1f}%" if rel1 is not None else ""
            rel6_str = f", 6m: {rel6:+.1f}%" if rel6 is not None else ""
            result["summary"] = (
                f"{sector} ({etf}) {sig} vs SPY: 3m {rel3:+.1f}%{rel1_str}{rel6_str}"
            )

        _cache_set(key, result)
        return result

    def get_estimate_revisions(self, ticker: str) -> dict:
        """Analyst EPS estimate revisions + earnings surprise history.

        Tier-1 signal: revisions momentum is one of the most-watched factors
        on sell-side desks. A stock with EPS being revised DOWN 30d is
        fighting a current — even at a "cheap" P/E. Surprise consistency is
        a separate dimension: companies that consistently beat by 5%+ have
        higher credibility on guidance.

        All data from yfinance — free, no LLM. Cached 6hr (revisions are
        updated by analysts on a weekly cadence at most).
        """
        ticker = ticker.upper()
        key = ("estimate_revisions", ticker)
        cached = _cache_get(key, 21600)  # 6hr
        if cached is not None:
            return cached

        result = {
            "revisions_signal": "unknown",  # strong_up / up / mixed / down / strong_down
            "fy0_up_30d": None,  # # analysts revising current FY EPS up in last 30d
            "fy0_down_30d": None,
            "fy1_up_30d": None,  # next FY
            "fy1_down_30d": None,
            "fy0_net_revisions_pct": None,  # (up-down) / total, -100 to +100
            "surprise_beat_rate": None,  # % of last 4 quarters beating consensus
            "surprise_avg_pct": None,  # mean surprise % across last 4q
            "summary": "Estimate revisions unavailable.",
        }

        try:
            t = yf.Ticker(ticker)

            # ── EPS revisions ───────────────────────────────────────
            try:
                rev = t.eps_revisions
                if rev is not None and not rev.empty:
                    # Expect index values like '0q', '+1q', '0y', '+1y'
                    if "0y" in rev.index:
                        row = rev.loc["0y"]
                        up = float(row.get("upLast30days") or 0)
                        dn = float(row.get("downLast30days") or 0)
                        result["fy0_up_30d"] = int(up)
                        result["fy0_down_30d"] = int(dn)
                        total = up + dn
                        if total > 0:
                            net = (up - dn) / total * 100
                            result["fy0_net_revisions_pct"] = round(net, 1)
                    if "+1y" in rev.index:
                        row = rev.loc["+1y"]
                        result["fy1_up_30d"] = int(row.get("upLast30days") or 0)
                        result["fy1_down_30d"] = int(row.get("downLast30days") or 0)
            except Exception as e:
                logger.debug(f"eps_revisions fetch failed for {ticker}: {e}")

            # ── Earnings surprise history ───────────────────────────
            try:
                hist = t.earnings_history
                if hist is not None and not hist.empty:
                    last4 = hist.tail(4)
                    surprises = []
                    beats = 0
                    for _, row in last4.iterrows():
                        sp = row.get("surprisePercent")
                        if sp is not None and not pd.isna(sp):
                            sp_pct = float(sp) * 100  # yfinance returns decimal
                            surprises.append(sp_pct)
                            if sp_pct > 0:
                                beats += 1
                    if surprises:
                        result["surprise_beat_rate"] = round(
                            beats / len(surprises) * 100, 1
                        )
                        result["surprise_avg_pct"] = round(
                            sum(surprises) / len(surprises), 2
                        )
            except Exception as e:
                logger.debug(f"earnings_history fetch failed for {ticker}: {e}")

            # ── Classify revisions signal ───────────────────────────
            net = result["fy0_net_revisions_pct"]
            if net is not None:
                if net >= 70:
                    result["revisions_signal"] = "strong_up"
                elif net >= 30:
                    result["revisions_signal"] = "up"
                elif net <= -70:
                    result["revisions_signal"] = "strong_down"
                elif net <= -30:
                    result["revisions_signal"] = "down"
                else:
                    result["revisions_signal"] = "mixed"

            # ── Build prompt-safe summary ───────────────────────────
            parts = []
            if result["fy0_up_30d"] is not None and result["fy0_down_30d"] is not None:
                sig = result["revisions_signal"]
                parts.append(
                    f"FY EPS revisions 30d: {result['fy0_up_30d']} up / "
                    f"{result['fy0_down_30d']} down ({sig}"
                    f", net {net:+.0f}%)"
                    if net is not None
                    else f"({sig})"
                )
            if result["surprise_beat_rate"] is not None:
                parts.append(
                    f"earnings beats: {result['surprise_beat_rate']:.0f}% of last 4q "
                    f"(avg surprise {result['surprise_avg_pct']:+.1f}%)"
                )
            if parts:
                result["summary"] = " | ".join(parts)

        except Exception as e:
            logger.debug(f"Estimate revisions fetch failed for {ticker}: {e}")

        _cache_set(key, result)
        return result

    def get_earnings_quality(self, ticker: str) -> dict:
        """Sloan accruals ratio: (Net Income − CFO) / Total Assets.

        Earnings driven by accounting accruals rather than cash are lower
        quality. Highest-accrual decile underperforms by ~10%/yr (Sloan 1996,
        replicated extensively). All inputs from yfinance financials.
        Cached 24hr (financials only change quarterly).
        """
        ticker = ticker.upper()
        key = ("earnings_quality", ticker)
        cached = _cache_get(key, 86400)
        if cached is not None:
            return cached

        result = {
            "accruals_ratio": None,  # decimal: (NI - CFO) / TA
            "accruals_signal": "unknown",  # clean / mixed / aggressive / very_aggressive
            "fcf_to_ni_ratio": None,  # FCF / Net Income — sanity check
            "summary": "Earnings quality data unavailable.",
        }

        try:
            t = yf.Ticker(ticker)

            # Use most-recent annual financials for stable signal
            fin = t.financials
            bs = t.balance_sheet
            cf = t.cashflow

            if (
                fin is None
                or fin.empty
                or bs is None
                or bs.empty
                or cf is None
                or cf.empty
            ):
                _cache_set(key, result)
                return result

            # yfinance columns are datetimes; take most-recent year
            fin_col = fin.columns[0]
            bs_col = bs.columns[0]
            cf_col = cf.columns[0]

            def safe_get(df, idx_options, col):
                for idx in idx_options:
                    if idx in df.index:
                        v = df.loc[idx, col]
                        if v is not None and not pd.isna(v):
                            return float(v)
                return None

            ni = safe_get(
                fin, ["Net Income", "Net Income Common Stockholders"], fin_col
            )
            cfo = safe_get(
                cf,
                [
                    "Operating Cash Flow",
                    "Total Cash From Operating Activities",
                    "Cash Flow From Continuing Operating Activities",
                ],
                cf_col,
            )
            ta = safe_get(bs, ["Total Assets"], bs_col)
            fcf = safe_get(cf, ["Free Cash Flow"], cf_col)
            if fcf is None and cfo is not None:
                capex = safe_get(
                    cf, ["Capital Expenditure", "Capital Expenditures"], cf_col
                )
                if capex is not None:
                    fcf = cfo + capex  # capex is negative in yfinance

            if ni is not None and cfo is not None and ta and ta > 0:
                accruals = (ni - cfo) / ta
                result["accruals_ratio"] = round(accruals, 4)
                # Sloan thresholds (annual decile cutoffs, approx)
                if accruals <= 0.02:
                    result["accruals_signal"] = "clean"  # NI ≤ CFO is best
                elif accruals < 0.05:
                    result["accruals_signal"] = "mixed"
                elif accruals < 0.10:
                    result["accruals_signal"] = "aggressive"
                else:
                    result["accruals_signal"] = "very_aggressive"

            if fcf is not None and ni is not None and ni != 0:
                result["fcf_to_ni_ratio"] = round(fcf / ni, 2)

            # Build summary
            parts = []
            if result["accruals_ratio"] is not None:
                parts.append(
                    f"accruals ratio {result['accruals_ratio']:+.3f} "
                    f"({result['accruals_signal']})"
                )
            if result["fcf_to_ni_ratio"] is not None:
                parts.append(f"FCF/NI {result['fcf_to_ni_ratio']:.2f}x")
            if parts:
                result["summary"] = " | ".join(parts)

        except Exception as e:
            logger.debug(f"Earnings quality fetch failed for {ticker}: {e}")

        _cache_set(key, result)
        return result

    def get_atr(self, ticker: str, window: int = 14) -> Optional[float]:
        """Average True Range (ATR-N). Returns absolute $ value.

        Used for volatility-aware position sizing: a stock with $5 ATR
        deserves a different position size than one with $0.50 ATR for
        the same dollar risk. Cached via the price_history cache.
        """
        df = self.get_price_history(ticker, period="3mo", interval="1d")
        if df is None or len(df) < window + 1:
            return None
        try:
            high = df["High"]
            low = df["Low"]
            close = df["Close"]
            prev_close = close.shift(1)
            tr = pd.concat(
                [(high - low), (high - prev_close).abs(), (low - prev_close).abs()],
                axis=1,
            ).max(axis=1)
            atr = tr.rolling(window=window, min_periods=window).mean().iloc[-1]
            if pd.isna(atr):
                return None
            return round(float(atr), 4)
        except Exception as e:
            logger.debug(f"ATR fetch failed for {ticker}: {e}")
            return None

    def get_vol_regime(self, ticker: str) -> dict:
        """Realized-vol regime classifier.

        Returns the trailing 21-day annualized realized volatility AND its
        percentile rank against the trailing 252-day distribution. This
        catches the situation that point-in-time ATR misses: a stock
        whose vol is currently exploding deserves smaller positions and
        wider stops than the same stock with quiet vol.

        Returns ``{rv_21d, rv_252d_median, percentile, regime, summary}``.
        Regime tiers:
          - "low"      pct < 25  → standard sizing
          - "normal"   25 ≤ pct < 75
          - "high"     75 ≤ pct < 90  → halve max position, widen stop 1.25x
          - "extreme"  pct ≥ 90       → third position, widen stop 1.5x
        """
        df = self.get_price_history(ticker, period="1y", interval="1d")
        if df is None or len(df) < 30:
            return {"regime": "unknown", "summary": "Vol regime unavailable."}
        try:
            close = df["Close"].astype(float)
            log_ret = np.log(close / close.shift(1)).dropna()
            if len(log_ret) < 22:
                return {"regime": "unknown", "summary": "Vol regime unavailable."}

            # Trailing 21d annualized vol (today)
            rv_21d = float(log_ret.iloc[-21:].std() * np.sqrt(252))

            # Full 252d distribution of rolling 21d annualized vols
            rolling = log_ret.rolling(window=21).std() * np.sqrt(252)
            rolling = rolling.dropna()
            if len(rolling) < 50:
                return {"regime": "unknown", "summary": "Vol regime unavailable."}

            # Percentile rank of today's vol in the trailing distribution
            sorted_vals = rolling.sort_values()
            rank = float((sorted_vals <= rv_21d).sum()) / float(len(sorted_vals))
            pct = round(rank * 100, 1)
            median_252d = float(rolling.median())

            if pct < 25:
                regime = "low"
            elif pct < 75:
                regime = "normal"
            elif pct < 90:
                regime = "high"
            else:
                regime = "extreme"

            return {
                "rv_21d": round(rv_21d, 4),
                "rv_252d_median": round(median_252d, 4),
                "percentile": pct,
                "regime": regime,
                "summary": (
                    f"Realized vol {rv_21d*100:.1f}% annualized "
                    f"({pct:.0f}th percentile of trailing 252d, regime={regime})"
                ),
            }
        except Exception as e:
            logger.debug(f"Vol regime fetch failed for {ticker}: {e}")
            return {"regime": "unknown", "summary": "Vol regime unavailable."}

    def get_options_implied_move(self, ticker: str) -> dict:
        """Options-implied move for the next earnings-bracketing expiry.

        Computes ATM straddle / spot — the market's pricing of the next
        ~earnings event move (call premium + put premium of the strike
        closest to spot, divided by spot). Higher than your bullish
        scenario? You're paying retail; the move is already priced in.

        Returns ``{"implied_move_pct": float|None, "expiry": str|None,
        "iv_avg": float|None, "spot": float, "summary": str}`` or a
        ``{"summary": ...}``-only dict when options aren't available.
        Cached 1 hour (option premiums tick faster than fundamentals).
        """
        key = ("options_implied", ticker)
        cached = _cache_get(key, 3600)
        if cached is not None:
            return cached

        out = {
            "implied_move_pct": None,
            "expiry": None,
            "iv_avg": None,
            "spot": None,
            "summary": "Options-implied move unavailable.",
        }
        try:
            t = yf.Ticker(ticker)
            expiries = list(t.options or [])
            if not expiries:
                _cache_set(key, out)
                return out

            # Spot from latest 1d bar (avoids a second .info call)
            df = self.get_price_history(ticker, period="5d")
            if df is None or df.empty:
                _cache_set(key, out)
                return out
            spot = float(df["Close"].iloc[-1])
            out["spot"] = spot

            # Pick the expiry that brackets the next earnings date if known,
            # otherwise just the nearest weekly/monthly expiry.
            target_expiry = expiries[0]
            try:
                earnings_data = self.get_earnings_data(ticker)
                nxt = (earnings_data or {}).get("next_earnings_date")
                if nxt:
                    nxt_str = str(nxt)[:10]
                    # First expiry on or after the earnings date
                    after = [e for e in expiries if e >= nxt_str]
                    if after:
                        target_expiry = after[0]
            except Exception:
                pass
            out["expiry"] = target_expiry

            chain = t.option_chain(target_expiry)
            calls = chain.calls
            puts = chain.puts
            if calls is None or puts is None or calls.empty or puts.empty:
                _cache_set(key, out)
                return out

            # ATM = strike closest to spot
            atm_call_idx = (calls["strike"] - spot).abs().idxmin()
            atm_put_idx = (puts["strike"] - spot).abs().idxmin()
            call_row = calls.loc[atm_call_idx]
            put_row = puts.loc[atm_put_idx]

            # Mid price preferred; fall back to lastPrice if bid/ask missing
            def _mid(row) -> Optional[float]:
                bid = row.get("bid")
                ask = row.get("ask")
                if bid is not None and ask is not None and bid > 0 and ask > 0:
                    return float((bid + ask) / 2.0)
                last = row.get("lastPrice")
                if last is not None and last > 0:
                    return float(last)
                return None

            call_mid = _mid(call_row)
            put_mid = _mid(put_row)
            if call_mid is None or put_mid is None:
                _cache_set(key, out)
                return out

            straddle = call_mid + put_mid
            implied_move_pct = (straddle / spot) * 100.0
            out["implied_move_pct"] = round(implied_move_pct, 2)

            # Average IV across the two ATM legs if available
            ivs = []
            for r in (call_row, put_row):
                iv = r.get("impliedVolatility")
                if iv is not None and 0 < iv < 5:  # filter junk
                    ivs.append(float(iv))
            if ivs:
                out["iv_avg"] = round(sum(ivs) / len(ivs) * 100, 1)

            iv_part = f", ATM IV {out['iv_avg']:.0f}%" if out["iv_avg"] else ""
            out["summary"] = (
                f"Options price a ±{implied_move_pct:.1f}% move "
                f"by {target_expiry} (ATM straddle ${straddle:.2f}{iv_part})."
            )
            _cache_set(key, out)
            return out
        except Exception as e:
            logger.debug(f"Options-implied move fetch failed for {ticker}: {e}")
            _cache_set(key, out)
            return out

    def get_batch_prices(self, tickers: list[str]) -> dict[str, float]:
        """Get current prices for a batch of tickers. Returns {ticker: price}."""
        result = {}
        if not tickers:
            return result
        try:
            data = yf.download(tickers, period="1d", progress=False, threads=True)
            if data.empty:
                return result
            close = data["Close"]
            if isinstance(close, pd.Series):
                # Single ticker returns a Series
                val = close.iloc[-1]
                if not pd.isna(val):
                    result[tickers[0]] = round(float(val), 2)
            else:
                for t in tickers:
                    if t in close.columns:
                        val = close[t].iloc[-1]
                        if not pd.isna(val):
                            result[t] = round(float(val), 2)
        except Exception as e:
            logger.error(f"Batch price fetch error: {e}")
            # Fallback: fetch individually
            for t in tickers:
                try:
                    info = yf.Ticker(t).fast_info
                    price = getattr(info, "last_price", None)
                    if price:
                        result[t] = round(float(price), 2)
                except Exception:
                    pass
        return result

    def _safe_round(self, val, decimals=2) -> Optional[float]:
        if val is None or (isinstance(val, float) and np.isnan(val)):
            return None
        return round(float(val), decimals)

    def _calc_support_resistance(
        self, df: pd.DataFrame, level_type: str, n_levels: int = 3
    ) -> list[float]:
        """Simple support/resistance from recent pivots."""
        recent = df.tail(60)
        current_price = float(recent["Close"].iloc[-1])
        levels = []

        for i in range(2, len(recent) - 2):
            if level_type == "support":
                if (
                    recent["Low"].iloc[i] < recent["Low"].iloc[i - 1]
                    and recent["Low"].iloc[i] < recent["Low"].iloc[i - 2]
                    and recent["Low"].iloc[i] < recent["Low"].iloc[i + 1]
                    and recent["Low"].iloc[i] < recent["Low"].iloc[i + 2]
                ):
                    lvl = float(recent["Low"].iloc[i])
                    if lvl < current_price:
                        levels.append(round(lvl, 2))
            else:
                if (
                    recent["High"].iloc[i] > recent["High"].iloc[i - 1]
                    and recent["High"].iloc[i] > recent["High"].iloc[i - 2]
                    and recent["High"].iloc[i] > recent["High"].iloc[i + 1]
                    and recent["High"].iloc[i] > recent["High"].iloc[i + 2]
                ):
                    lvl = float(recent["High"].iloc[i])
                    if lvl > current_price:
                        levels.append(round(lvl, 2))

        levels = sorted(set(levels), reverse=(level_type == "resistance"))
        return levels[:n_levels]

    def get_chart_data(
        self, ticker: str, period: str = "1y", interval: str = "1d"
    ) -> list[dict]:
        """Get OHLCV data formatted for charting."""
        df = self.get_price_history(ticker, period=period, interval=interval)
        if df is None or df.empty:
            return []

        # Intraday intervals need UNIX timestamps for lightweight-charts
        is_intraday = interval in ("1m", "5m", "15m", "30m", "1h", "90m")

        close = df["Close"]
        records = []
        for idx, row in df.iterrows():
            if is_intraday:
                time_val = (
                    int(idx.timestamp()) if hasattr(idx, "timestamp") else str(idx)
                )
            elif hasattr(idx, "strftime"):
                time_val = idx.strftime("%Y-%m-%d")
            else:
                time_val = str(idx)
            records.append(
                {
                    "time": time_val,
                    "open": round(float(row["Open"]), 2),
                    "high": round(float(row["High"]), 2),
                    "low": round(float(row["Low"]), 2),
                    "close": round(float(row["Close"]), 2),
                    "volume": int(row["Volume"]),
                }
            )

        # Add RSI and MACD
        if len(close) >= 14:
            rsi = ta.momentum.RSIIndicator(close, window=14).rsi()
            macd_ind = ta.trend.MACD(
                close, window_slow=26, window_fast=12, window_sign=9
            )
            macd_line = macd_ind.macd()
            macd_signal = macd_ind.macd_signal()
            macd_hist = macd_ind.macd_diff()

            for i, rec in enumerate(records):
                rec["rsi"] = (
                    self._safe_round(rsi.iloc[i])
                    if i < len(rsi) and not pd.isna(rsi.iloc[i])
                    else None
                )
                rec["macd"] = (
                    self._safe_round(macd_line.iloc[i])
                    if i < len(macd_line) and not pd.isna(macd_line.iloc[i])
                    else None
                )
                rec["macd_signal"] = (
                    self._safe_round(macd_signal.iloc[i])
                    if i < len(macd_signal) and not pd.isna(macd_signal.iloc[i])
                    else None
                )
                rec["macd_hist"] = (
                    self._safe_round(macd_hist.iloc[i])
                    if i < len(macd_hist) and not pd.isna(macd_hist.iloc[i])
                    else None
                )

        return records

    def get_earnings_data(self, ticker: str) -> dict:
        """Get earnings data from yfinance (financials, balance sheet, cash flow, company info)."""
        key = ("earnings_data", ticker)
        cached = _cache_get(key, _DEFAULT_TTL)
        if cached is not None:
            return cached
        try:
            stock = yf.Ticker(ticker)
            result = {}

            # Quarterly financials
            try:
                qf = stock.quarterly_financials
                if qf is not None and not qf.empty:
                    latest_q = qf.iloc[:, 0]
                    prev_year_q = qf.iloc[:, 3] if qf.shape[1] > 3 else None

                    result["quarterly_financials"] = {
                        "revenue": self._safe_series_val(latest_q, "Total Revenue"),
                        "gross_profit": self._safe_series_val(latest_q, "Gross Profit"),
                        "operating_income": self._safe_series_val(
                            latest_q, "Operating Income"
                        ),
                        "net_income": self._safe_series_val(latest_q, "Net Income"),
                        "ebitda": self._safe_series_val(latest_q, "EBITDA"),
                        "quarter_date": (
                            str(qf.columns[0].date())
                            if hasattr(qf.columns[0], "date")
                            else str(qf.columns[0])
                        ),
                    }
                    if prev_year_q is not None:
                        result["yoy_comparison"] = {
                            "revenue_prev_year": self._safe_series_val(
                                prev_year_q, "Total Revenue"
                            ),
                            "net_income_prev_year": self._safe_series_val(
                                prev_year_q, "Net Income"
                            ),
                        }
            except Exception:
                pass

            # Quarterly balance sheet
            try:
                bs = stock.quarterly_balance_sheet
                if bs is not None and not bs.empty:
                    latest = bs.iloc[:, 0]
                    result["balance_sheet"] = {
                        "total_assets": self._safe_series_val(latest, "Total Assets"),
                        "total_debt": self._safe_series_val(latest, "Total Debt"),
                        "cash_and_equivalents": self._safe_series_val(
                            latest, "Cash And Cash Equivalents"
                        ),
                        "total_equity": self._safe_series_val(
                            latest, "Stockholders Equity"
                        ),
                    }
            except Exception:
                pass

            # Cash flow
            try:
                cf = stock.quarterly_cashflow
                if cf is not None and not cf.empty:
                    latest = cf.iloc[:, 0]
                    result["cash_flow"] = {
                        "operating_cash_flow": self._safe_series_val(
                            latest, "Operating Cash Flow"
                        ),
                        "free_cash_flow": self._safe_series_val(
                            latest, "Free Cash Flow"
                        ),
                        "capex": self._safe_series_val(latest, "Capital Expenditure"),
                    }
            except Exception:
                pass

            # Company info for context
            try:
                info = stock.info
                result["company_info"] = {
                    "name": info.get("longName", ""),
                    "sector": info.get("sector", ""),
                    "industry": info.get("industry", ""),
                    "description": info.get("longBusinessSummary", "")[:500],
                    "employees": info.get("fullTimeEmployees"),
                    "eps_trailing": info.get("trailingEps"),
                    "eps_forward": info.get("forwardEps"),
                    "revenue_per_share": info.get("revenuePerShare"),
                    "earnings_date": (
                        str(info.get("earningsDate", [""])[0])
                        if info.get("earningsDate")
                        else None
                    ),
                }
            except Exception:
                pass

            _cache_set(key, result)
            return result
        except Exception as e:
            logger.error(f"Earnings data fetch failed for {ticker}: {e}")
            return {}

    def _safe_series_val(self, series, key):
        """Safely extract a value from a pandas Series."""
        try:
            if key in series.index:
                val = series[key]
                if val is not None and str(val) != "nan":
                    return float(val)
        except Exception:
            pass
        return None


yfinance_client = YFinanceClient()
