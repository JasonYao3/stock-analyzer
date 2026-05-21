import asyncio
import math
import logging
import time
from fastapi import APIRouter, Query
from app.data_sources.yfinance_client import yfinance_client
from app.data_sources.fred import fred_client
from app.models.schemas import MarketOverview, MarketIndex
from datetime import datetime

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/market", tags=["market"])

# TTL cache for FRED macro indicators. The underlying series update slowly
# (CPI/PPI/unemployment monthly, GDP quarterly, Treasury yields daily) and
# FRED's free tier is rate-limited, so refreshing weekly is plenty.
_macro_cache: dict = {"data": None, "ts": 0.0}
_MACRO_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days
_macro_lock = asyncio.Lock()


def _sanitize(obj):
    """Replace NaN/Inf floats with None so JSON serialization succeeds."""
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    return obj


# US + Canada indices only
INDEX_SYMBOLS = ["^GSPC", "^IXIC", "^DJI", "^RUT", "^GSPTSE"]

INDEX_NAMES = {
    "^GSPC": "S&P 500",
    "^IXIC": "Nasdaq",
    "^DJI": "Dow Jones",
    "^RUT": "Russell 2000",
    "^GSPTSE": "S&P/TSX",
}


@router.get("/overview", response_model=MarketOverview)
async def get_market_overview():
    """Get US + Canada market indices overview."""
    loop = asyncio.get_event_loop()
    indices_data = await loop.run_in_executor(
        None, yfinance_client.get_index_data, INDEX_SYMBOLS
    )

    indices = [
        MarketIndex(
            symbol=d["symbol"],
            name=INDEX_NAMES.get(d["symbol"], d["name"]),
            price=d["price"],
            change=d["change"],
            change_pct=d["change_pct"],
            open=d.get("open"),
            high=d.get("high"),
            low=d.get("low"),
            previous_close=d.get("previous_close"),
            sparkline=d.get("sparkline", []),
        )
        for d in indices_data
    ]

    return MarketOverview(
        indices=indices,
        updated_at=datetime.utcnow().isoformat(),
    )


@router.get("/chart/{ticker}")
async def get_chart_data(
    ticker: str,
    period: str = Query("1y", description="1mo, 3mo, 6mo, 1y, 2y, 5y"),
    interval: str = Query("1d", description="1m, 5m, 15m, 30m, 1h, 1d"),
):
    """Get OHLCV data for charting."""
    ticker = ticker.upper().strip()
    loop = asyncio.get_event_loop()
    data = await loop.run_in_executor(
        None, yfinance_client.get_chart_data, ticker, period, interval
    )

    info = await loop.run_in_executor(None, yfinance_client.get_stock_info, ticker)

    # Fetch treasury yields from FRED (non-blocking)
    treasury = {}
    try:
        macro = await loop.run_in_executor(None, fred_client.get_macro_data)
        for ind in macro.get("indicators", []):
            if ind["name"] in (
                "treasury_2y",
                "treasury_5y",
                "treasury_10y",
                "treasury_30y",
            ):
                treasury[ind["name"]] = ind["value"]
    except Exception:
        pass

    # Live price: prefer info, fall back to last candle close
    price = (
        info.get("currentPrice")
        or info.get("regularMarketPrice")
        or info.get("previousClose")
    )
    if price is None and data:
        try:
            price = data[-1].get("close")
        except Exception:
            price = None

    prev_close = info.get("regularMarketPreviousClose") or info.get("previousClose")
    change_pct = None
    if price is not None and prev_close:
        try:
            change_pct = ((price - prev_close) / prev_close) * 100
        except Exception:
            change_pct = None

    # Next earnings date — yfinance returns a list[Timestamp] under earningsDate
    next_earnings_date = None
    try:
        ed = info.get("earningsDate")
        if ed:
            if isinstance(ed, list) and ed:
                ed = ed[0]
            if hasattr(ed, "strftime"):
                next_earnings_date = ed.strftime("%Y-%m-%d")
            else:
                next_earnings_date = str(ed)[:10]
    except Exception:
        pass

    # Earnings timestamp (epoch) → ISO date as a secondary path
    if not next_earnings_date:
        try:
            ts = info.get("earningsTimestamp")
            if ts:
                next_earnings_date = datetime.fromtimestamp(int(ts)).strftime(
                    "%Y-%m-%d"
                )
        except Exception:
            pass

    most_recent_quarter = None
    try:
        mrq = info.get("mostRecentQuarter")
        if mrq:
            most_recent_quarter = datetime.fromtimestamp(int(mrq)).strftime("%Y-%m-%d")
    except Exception:
        pass

    return _sanitize(
        {
            "ticker": ticker,
            "period": period,
            "interval": interval,
            "candles": data,
            "info": {
                "name": info.get("shortName") or info.get("longName") or ticker,
                "price": price,
                "previous_close": prev_close,
                "change_pct": change_pct,
                "currency": info.get("currency"),
                "exchange": info.get("exchange") or info.get("fullExchangeName"),
                "country": info.get("country"),
                "sector": info.get("sector"),
                "industry": info.get("industry"),
                "pe_ratio": info.get("trailingPE"),
                "forward_pe": info.get("forwardPE"),
                "pb_ratio": info.get("priceToBook"),
                "ps_ratio": info.get("priceToSalesTrailing12Months"),
                "beta": info.get("beta"),
                "market_cap": info.get("marketCap"),
                "dividend_yield": info.get("dividendYield"),
                "roe": info.get("returnOnEquity"),
                "profit_margin": info.get("profitMargins"),
                "debt_to_equity": info.get("debtToEquity"),
                "fifty_two_week_high": info.get("fiftyTwoWeekHigh"),
                "fifty_two_week_low": info.get("fiftyTwoWeekLow"),
                "next_earnings_date": next_earnings_date,
                "most_recent_quarter": most_recent_quarter,
                **treasury,
            },
        }
    )


MACRO_DISPLAY_NAMES = {
    "cpi": "CPI",
    "core_cpi": "Core CPI",
    "ppi": "PPI",
    "gdp": "GDP",
    "gdp_growth": "GDP Growth",
    "unemployment": "Unemployment",
    "fed_funds": "Fed Funds Rate",
    "treasury_2y": "2Y Treasury",
    "treasury_5y": "5Y Treasury",
    "treasury_10y": "10Y Treasury",
    "treasury_30y": "30Y Treasury",
}


@router.get("/macro")
async def get_macro_indicators():
    """Get current FRED macro indicators for the dashboard.

    Cached for 6h to stay under FRED's free-tier rate limits.
    """
    now = time.time()
    cached = _macro_cache.get("data")
    if cached and (now - _macro_cache["ts"]) < _MACRO_TTL_SECONDS:
        return cached

    async with _macro_lock:
        now = time.time()
        cached = _macro_cache.get("data")
        if cached and (now - _macro_cache["ts"]) < _MACRO_TTL_SECONDS:
            return cached

        loop = asyncio.get_event_loop()
        try:
            data = await loop.run_in_executor(None, fred_client.get_macro_data)
            indicators = data.get("indicators", [])
            for ind in indicators:
                ind["display_name"] = MACRO_DISPLAY_NAMES.get(ind["name"], ind["name"])
            payload = _sanitize(
                {
                    "indicators": indicators,
                    "updated_at": datetime.utcnow().isoformat(),
                }
            )
            # Only cache non-empty responses so transient FRED outages
            # don't poison the cache for 6h.
            if indicators:
                _macro_cache["data"] = payload
                _macro_cache["ts"] = time.time()
            return payload
        except Exception as e:
            logger.error("Failed to fetch macro indicators: %s", e)
            if cached:
                return cached
            return {
                "indicators": [],
                "updated_at": datetime.utcnow().isoformat(),
            }
