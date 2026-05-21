import asyncio
from app.agents.base import BaseAgent
from app.data_sources.yfinance_client import yfinance_client
from app.models.schemas import MarketAnalysis, TechnicalSignal, LLMMarketAnalysis
from app.llm.prompts import MARKET_AGENT_PROMPT


class MarketAgent(BaseAgent):
    name = "market"
    phase = 1

    async def collect_data(self, ticker: str, **kwargs) -> dict:
        loop = asyncio.get_event_loop()
        technicals = await loop.run_in_executor(
            None, yfinance_client.get_technicals, ticker
        )
        info = await loop.run_in_executor(None, yfinance_client.get_stock_info, ticker)
        return {"technicals": technicals, "info": info}

    async def analyze(self, ticker: str, data: dict, **kwargs) -> MarketAnalysis:
        tech = data.get("technicals", {})

        if not tech:
            return MarketAnalysis(
                ticker=ticker,
                current_price=0,
                price_change_pct=0,
                volume=0,
                avg_volume=0,
                fifty_two_week_high=0,
                fifty_two_week_low=0,
                summary="Insufficient data for technical analysis.",
            )

        prompt = MARKET_AGENT_PROMPT.format(
            ticker=ticker,
            current_price=tech.get("current_price", 0),
            price_change_pct=tech.get("price_change_pct", 0),
            rsi=tech.get("rsi_14", "N/A"),
            macd=tech.get("macd_value", "N/A"),
            macd_signal=tech.get("macd_signal", "N/A"),
            macd_histogram=tech.get("macd_histogram", "N/A"),
            bb_upper=tech.get("bollinger_upper", "N/A"),
            bb_middle=tech.get("bollinger_middle", "N/A"),
            bb_lower=tech.get("bollinger_lower", "N/A"),
            sma_50=tech.get("sma_50", "N/A"),
            sma_200=tech.get("sma_200", "N/A"),
            support_levels=tech.get("support_levels", []),
            resistance_levels=tech.get("resistance_levels", []),
            high_52w=tech.get("fifty_two_week_high", "N/A"),
            low_52w=tech.get("fifty_two_week_low", "N/A"),
            volume=tech.get("volume", 0),
            avg_volume=tech.get("avg_volume", 0),
        )

        try:
            # Use simplified schema — LLM only generates trend + summary
            llm_result = await self.llm_structured(prompt, LLMMarketAnalysis)
            result = self._build_from_data(ticker, tech)
            result.trend = llm_result.trend
            result.trend_strength = llm_result.trend_strength
            result.detailed_analysis = llm_result.detailed_analysis
            result.summary = llm_result.summary
            return result
        except Exception:
            # Fallback: build result from raw data without LLM
            return self._build_from_data(ticker, tech)

    def _build_from_data(self, ticker: str, tech: dict) -> MarketAnalysis:
        signals = []
        rsi = tech.get("rsi_14")
        if rsi is not None:
            if rsi < 30:
                sig = "bullish"
                desc = "RSI oversold, potential bounce"
            elif rsi > 70:
                sig = "bearish"
                desc = "RSI overbought, potential pullback"
            else:
                sig = "neutral"
                desc = "RSI in neutral range"
            signals.append(
                TechnicalSignal(
                    indicator="RSI", value=rsi, signal=sig, description=desc
                )
            )

        macd_hist = tech.get("macd_histogram")
        if macd_hist is not None:
            sig = "bullish" if macd_hist > 0 else "bearish"
            desc = (
                "MACD histogram positive, momentum up"
                if macd_hist > 0
                else "MACD histogram negative, momentum down"
            )
            signals.append(
                TechnicalSignal(
                    indicator="MACD", value=macd_hist, signal=sig, description=desc
                )
            )

        # Determine trend
        sma_50 = tech.get("sma_50")
        sma_200 = tech.get("sma_200")
        price = tech.get("current_price", 0)
        if sma_50 and sma_200:
            if price > sma_50 > sma_200:
                trend = "bullish"
            elif price < sma_50 < sma_200:
                trend = "bearish"
            else:
                trend = "neutral"
        else:
            trend = "neutral"

        return MarketAnalysis(
            ticker=ticker,
            current_price=tech.get("current_price", 0),
            price_change_pct=tech.get("price_change_pct", 0),
            volume=tech.get("volume", 0),
            avg_volume=tech.get("avg_volume", 0),
            fifty_two_week_high=tech.get("fifty_two_week_high", 0),
            fifty_two_week_low=tech.get("fifty_two_week_low", 0),
            sma_50=sma_50,
            sma_200=sma_200,
            rsi_14=rsi,
            macd_value=tech.get("macd_value"),
            macd_signal=tech.get("macd_signal"),
            macd_histogram=macd_hist,
            bollinger_upper=tech.get("bollinger_upper"),
            bollinger_middle=tech.get("bollinger_middle"),
            bollinger_lower=tech.get("bollinger_lower"),
            support_levels=tech.get("support_levels", []),
            resistance_levels=tech.get("resistance_levels", []),
            signals=signals,
            trend=trend,
            summary=f"{ticker} is in a {trend} trend.",
        )


market_agent = MarketAgent()
