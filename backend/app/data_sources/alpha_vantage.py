import httpx
import logging
from typing import Optional
from app.config import settings

logger = logging.getLogger(__name__)

BASE_URL = "https://www.alphavantage.co/query"


class AlphaVantageClient:
    """Fundamental data from Alpha Vantage free tier (5 calls/min, 500/day)."""

    def __init__(self):
        self.api_key = settings.alpha_vantage_key

    async def get_fundamentals(self, ticker: str) -> dict:
        """Get key fundamental ratios for a stock."""
        if not self.api_key:
            logger.warning("Alpha Vantage API key not set, skipping fundamentals")
            return {}

        result = {}

        # Company overview has most ratios we need
        overview = await self._fetch("OVERVIEW", ticker)
        if overview:
            result.update(
                {
                    "pe_ratio": self._safe_float(overview.get("PERatio")),
                    "forward_pe": self._safe_float(overview.get("ForwardPE")),
                    "pb_ratio": self._safe_float(
                        overview.get("PriceToBookRatio")
                    ),
                    "ps_ratio": self._safe_float(
                        overview.get("PriceToSalesRatioTTM")
                    ),
                    "peg_ratio": self._safe_float(overview.get("PEGRatio")),
                    "roe": self._safe_float(
                        overview.get("ReturnOnEquityTTM")
                    ),
                    "profit_margin": self._safe_float(
                        overview.get("ProfitMargin")
                    ),
                    "operating_margin": self._safe_float(
                        overview.get("OperatingMarginTTM")
                    ),
                    "debt_to_equity": self._safe_float(
                        overview.get("DebtToEquity")
                    ),
                    "current_ratio": self._safe_float(
                        overview.get("CurrentRatio")
                    ),
                    "revenue_growth": self._safe_float(
                        overview.get("QuarterlyRevenueGrowthYOY")
                    ),
                    "earnings_growth": self._safe_float(
                        overview.get("QuarterlyEarningsGrowthYOY")
                    ),
                    "eps": self._safe_float(overview.get("EPS")),
                    "dividend_yield": self._safe_float(
                        overview.get("DividendYield")
                    ),
                    "market_cap": self._safe_float(
                        overview.get("MarketCapitalization")
                    ),
                    "beta": self._safe_float(overview.get("Beta")),
                    "name": overview.get("Name", ""),
                    "sector": overview.get("Sector", ""),
                    "industry": overview.get("Industry", ""),
                }
            )

        return result

    async def _fetch(self, function: str, symbol: str) -> Optional[dict]:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                params = {
                    "function": function,
                    "symbol": symbol,
                    "apikey": self.api_key,
                }
                resp = await client.get(BASE_URL, params=params)
                resp.raise_for_status()
                data = resp.json()

                # Check for rate limit or error messages
                if "Note" in data or "Information" in data:
                    msg = data.get("Note") or data.get("Information")
                    logger.warning(f"Alpha Vantage rate limit: {msg}")
                    return None
                if "Error Message" in data:
                    logger.error(
                        f"Alpha Vantage error: {data['Error Message']}"
                    )
                    return None

                return data
        except Exception as e:
            logger.error(f"Alpha Vantage fetch error: {e}")
            return None

    def _safe_float(self, val) -> Optional[float]:
        if val is None or val == "None" or val == "-" or val == "":
            return None
        try:
            result = float(val)
            # Convert percentages expressed as decimals (e.g., 0.15 for 15%)
            # Alpha Vantage returns margins/yields as decimals
            return result
        except (ValueError, TypeError):
            return None


alpha_vantage_client = AlphaVantageClient()
