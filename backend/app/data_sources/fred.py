import logging
from typing import Optional
from datetime import datetime, timedelta
from app.config import settings

logger = logging.getLogger(__name__)

# FRED series IDs for key macro indicators
SERIES_MAP = {
    "cpi": "CPIAUCSL",  # Consumer Price Index
    "core_cpi": "CPILFESL",  # Core CPI (ex food & energy)
    "ppi": "PPIACO",  # Producer Price Index
    "gdp": "GDP",  # Gross Domestic Product
    "gdp_growth": "A191RL1Q225SBEA",  # Real GDP growth rate
    "unemployment": "UNRATE",  # Unemployment Rate
    "fed_funds": "FEDFUNDS",  # Federal Funds Rate
    "treasury_5y": "DGS5",  # 5-Year Treasury Yield
    "treasury_10y": "DGS10",  # 10-Year Treasury Yield
    "treasury_30y": "DGS30",  # 30-Year Treasury Yield
    "treasury_2y": "DGS2",  # 2-Year Treasury Yield
}


class FREDClient:
    """Macroeconomic data from Federal Reserve Economic Data (FRED)."""

    def __init__(self):
        self.api_key = settings.fred_api_key
        self._fred = None

    def _get_fred(self):
        if self._fred is None and self.api_key:
            from fredapi import Fred

            self._fred = Fred(api_key=self.api_key)
        return self._fred

    def get_macro_data(self) -> dict:
        """Get latest values for key macroeconomic indicators."""
        if not self.api_key:
            logger.warning("FRED API key not set, skipping macro data")
            return {}

        fred = self._get_fred()
        if not fred:
            return {}

        result = {"indicators": []}
        end_date = datetime.now()
        start_date = end_date - timedelta(days=365)

        for name, series_id in SERIES_MAP.items():
            try:
                data = fred.get_series(
                    series_id,
                    observation_start=start_date,
                    observation_end=end_date,
                )
                if data is not None and len(data) > 0:
                    # Drop NaN values
                    data = data.dropna()
                    if len(data) == 0:
                        continue

                    current = float(data.iloc[-1])
                    previous = float(data.iloc[-2]) if len(data) > 1 else None
                    change = round(current - previous, 4) if previous else None
                    date_str = str(data.index[-1].date())

                    result["indicators"].append(
                        {
                            "name": name,
                            "series_id": series_id,
                            "value": round(current, 4),
                            "previous": round(previous, 4) if previous else None,
                            "change": change,
                            "date": date_str,
                        }
                    )

                    # Store fed funds rate at top level for easy access
                    if name == "fed_funds":
                        result["fed_funds_rate"] = round(current, 2)
            except Exception as e:
                logger.error(f"FRED error for {name} ({series_id}): {e}")

        return result

    def get_indicator(self, name: str) -> Optional[dict]:
        """Get a single macro indicator by name."""
        if name not in SERIES_MAP:
            return None

        fred = self._get_fred()
        if not fred:
            return None

        try:
            series_id = SERIES_MAP[name]
            data = fred.get_series(series_id)
            data = data.dropna()
            if len(data) == 0:
                return None

            return {
                "name": name,
                "value": float(data.iloc[-1]),
                "previous": float(data.iloc[-2]) if len(data) > 1 else None,
                "date": str(data.index[-1].date()),
            }
        except Exception as e:
            logger.error(f"FRED error for {name}: {e}")
            return None

    def classify_macro_regime(self, macro: dict) -> dict:
        """Classify the current macro environment into a small set of regimes.

        Drives the synthesizer prompt's macro-conditioning rule. Historical
        truth: growth/long-duration stocks rally hardest in falling-rate /
        disinflation regimes; value/quality outperforms in hiking + sticky
        inflation. The classifier turns raw FRED data into one of:

          - "cutting_disinflation"   (cuts in motion + CPI falling)
          - "cutting_inflation"      (cuts but CPI rising — stagflation watch)
          - "neutral"                (rates stable)
          - "hiking_disinflation"    (rates rising but inflation cooling)
          - "hiking_inflation"       (rates rising + inflation rising — worst for risk)
          - "unknown"                (insufficient data)

        Returns ``{"regime": str, "fed_funds": float|None,
        "cpi_yoy": float|None, "summary": str}``.
        """
        out = {
            "regime": "unknown",
            "fed_funds": None,
            "cpi_yoy": None,
            "summary": "Macro regime unknown (FRED data unavailable).",
        }
        if not macro or not macro.get("indicators"):
            return out

        # Pull fed funds (level + change) and CPI YoY change
        by_name = {ind["name"]: ind for ind in macro["indicators"]}
        ff = by_name.get("fed_funds")
        cpi = by_name.get("cpi")  # CPI level; we need YoY
        if ff:
            out["fed_funds"] = ff["value"]

        # CPI YoY: compare current level to ~12 months ago. The macro data
        # only gives us last 2 datapoints here, so use the sign of the
        # recent monthly change as a proxy for the trend.
        cpi_trend_up = False
        cpi_trend_down = False
        if cpi and cpi.get("change") is not None:
            ch = cpi["change"]
            if ch > 0.1:
                cpi_trend_up = True
            elif ch < -0.1:
                cpi_trend_down = True

        # Rate-direction trend (using FF change month-over-month)
        rate_up = False
        rate_down = False
        if ff and ff.get("change") is not None:
            ch = ff["change"]
            if ch >= 0.1:
                rate_up = True
            elif ch <= -0.1:
                rate_down = True

        if rate_down and cpi_trend_down:
            out["regime"] = "cutting_disinflation"
        elif rate_down and cpi_trend_up:
            out["regime"] = "cutting_inflation"
        elif rate_up and cpi_trend_down:
            out["regime"] = "hiking_disinflation"
        elif rate_up and cpi_trend_up:
            out["regime"] = "hiking_inflation"
        else:
            out["regime"] = "neutral"

        ff_str = (
            f"FF {out['fed_funds']:.2f}%" if out["fed_funds"] is not None else "FF n/a"
        )
        out["summary"] = f"{out['regime'].replace('_', ' ')} ({ff_str})"
        return out


fred_client = FREDClient()
