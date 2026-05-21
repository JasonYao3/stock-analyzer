import asyncio
from app.agents.base import BaseAgent
from app.data_sources.alpha_vantage import alpha_vantage_client
from app.data_sources.fred import fred_client
from app.data_sources.yfinance_client import yfinance_client
from app.models.schemas import (
    FundamentalsAnalysis,
    MacroIndicator,
    LLMFundamentalsAnalysis,
)
from app.llm.prompts import FUNDAMENTALS_AGENT_PROMPT


class FundamentalsAgent(BaseAgent):
    name = "fundamentals"
    phase = 1

    async def collect_data(self, ticker: str, **kwargs) -> dict:
        loop = asyncio.get_event_loop()

        # Fetch from multiple sources in parallel
        av_task = alpha_vantage_client.get_fundamentals(ticker)
        yf_task = loop.run_in_executor(None, yfinance_client.get_stock_info, ticker)
        fred_task = loop.run_in_executor(None, fred_client.get_macro_data)
        earnings_task = loop.run_in_executor(
            None, yfinance_client.get_earnings_data, ticker
        )
        peers_task = loop.run_in_executor(
            None, yfinance_client.get_peer_comparison, ticker
        )

        av_data, yf_info, macro_data, earnings_data, peers_data = await asyncio.gather(
            av_task,
            yf_task,
            fred_task,
            earnings_task,
            peers_task,
            return_exceptions=True,
        )

        # Handle exceptions from gather
        if isinstance(av_data, Exception):
            av_data = {}
        if isinstance(yf_info, Exception):
            yf_info = {}
        if isinstance(macro_data, Exception):
            macro_data = {}
        if isinstance(earnings_data, Exception):
            earnings_data = {}
        if isinstance(peers_data, Exception):
            peers_data = {}

        return {
            "alpha_vantage": av_data,
            "yfinance": yf_info,
            "macro": macro_data,
            "earnings": earnings_data,
            "peers": peers_data,
        }

    async def analyze(self, ticker: str, data: dict, **kwargs) -> FundamentalsAnalysis:
        av = data.get("alpha_vantage", {})
        yf = data.get("yfinance", {})
        macro = data.get("macro", {})
        earnings = data.get("earnings", {})
        peers = data.get("peers", {}) or {}

        # Extract earnings financial data
        qf = earnings.get("quarterly_financials", {})
        bs = earnings.get("balance_sheet", {})
        cf = earnings.get("cash_flow", {})
        ci = earnings.get("company_info", {})

        # Next earnings date
        next_earnings_date = None
        ts = yf.get("earningsTimestampStart") or yf.get("earningsTimestamp")
        if ts:
            from datetime import datetime, timezone

            try:
                next_earnings_date = datetime.fromtimestamp(
                    ts, tz=timezone.utc
                ).strftime("%Y-%m-%d")
            except Exception:
                pass

        # Merge fundamentals — prefer Alpha Vantage, fallback to yfinance
        fundamentals = {
            "pe_ratio": av.get("pe_ratio") or yf.get("trailingPE"),
            "forward_pe": av.get("forward_pe") or yf.get("forwardPE"),
            "pb_ratio": av.get("pb_ratio") or yf.get("priceToBook"),
            "ps_ratio": av.get("ps_ratio") or yf.get("priceToSalesTrailing12Months"),
            "peg_ratio": av.get("peg_ratio") or yf.get("pegRatio"),
            "roe": av.get("roe") or yf.get("returnOnEquity"),
            "profit_margin": av.get("profit_margin") or yf.get("profitMargins"),
            "operating_margin": av.get("operating_margin")
            or yf.get("operatingMargins"),
            "debt_to_equity": av.get("debt_to_equity") or yf.get("debtToEquity"),
            "current_ratio": av.get("current_ratio") or yf.get("currentRatio"),
            "revenue_growth": av.get("revenue_growth") or yf.get("revenueGrowth"),
            "earnings_growth": av.get("earnings_growth") or yf.get("earningsGrowth"),
            "eps": av.get("eps") or yf.get("trailingEps"),
            "dividend_yield": av.get("dividend_yield") or yf.get("dividendYield"),
            "market_cap": av.get("market_cap") or yf.get("marketCap"),
            "beta": av.get("beta") or yf.get("beta"),
        }

        # Format macro data for prompt
        macro_text = ""
        macro_indicators = []
        for ind in macro.get("indicators", []):
            macro_text += (
                f"- {ind['name'].upper()}: {ind['value']}"
                f" (prev: {ind.get('previous', 'N/A')},"
                f" change: {ind.get('change', 'N/A')})"
                f" as of {ind['date']}\n"
            )
            macro_indicators.append(
                MacroIndicator(
                    name=ind["name"],
                    value=ind["value"],
                    previous=ind.get("previous"),
                    change=ind.get("change"),
                    date=ind["date"],
                )
            )

        if not macro_text:
            macro_text = "Macro data unavailable."

        # Convert percentages for display
        def fmt_pct(val):
            if val is None:
                return "N/A"
            if isinstance(val, (int, float)):
                if abs(val) < 1:  # likely a decimal like 0.15 = 15%
                    return f"{val * 100:.1f}"
                return f"{val:.1f}"
            return str(val)

        def fmt_val(val):
            if val is None:
                return "N/A"
            if isinstance(val, (int, float)):
                if val > 1e12:
                    return f"{val/1e12:.1f}T"
                if val > 1e9:
                    return f"{val/1e9:.1f}B"
                if val > 1e6:
                    return f"{val/1e6:.1f}M"
                return f"{val:.2f}"
            return str(val)

        # Build financial context from earnings data
        financial_lines = []
        if qf.get("revenue"):
            financial_lines.append(f"Revenue: {fmt_val(qf['revenue'])}")
        if qf.get("gross_profit"):
            financial_lines.append(f"Gross Profit: {fmt_val(qf['gross_profit'])}")
        if qf.get("operating_income"):
            financial_lines.append(
                f"Operating Income: {fmt_val(qf['operating_income'])}"
            )
        if qf.get("net_income"):
            financial_lines.append(f"Net Income: {fmt_val(qf['net_income'])}")
        if qf.get("ebitda"):
            financial_lines.append(f"EBITDA: {fmt_val(qf['ebitda'])}")
        if cf.get("free_cash_flow"):
            financial_lines.append(f"Free Cash Flow: {fmt_val(cf['free_cash_flow'])}")
        if bs.get("total_debt"):
            financial_lines.append(f"Total Debt: {fmt_val(bs['total_debt'])}")
        if bs.get("cash_and_equivalents"):
            financial_lines.append(
                f"Cash & Equivalents: {fmt_val(bs['cash_and_equivalents'])}"
            )
        if qf.get("quarter_date"):
            financial_lines.insert(0, f"Most Recent Quarter: {qf['quarter_date']}")
        financial_context = (
            "\n".join(financial_lines)
            if financial_lines
            else "Financial statement data unavailable."
        )

        prompt = FUNDAMENTALS_AGENT_PROMPT.format(
            ticker=ticker,
            pe_ratio=fmt_val(fundamentals["pe_ratio"]),
            forward_pe=fmt_val(fundamentals["forward_pe"]),
            pb_ratio=fmt_val(fundamentals["pb_ratio"]),
            ps_ratio=fmt_val(fundamentals["ps_ratio"]),
            peg_ratio=fmt_val(fundamentals["peg_ratio"]),
            roe=fmt_pct(fundamentals["roe"]),
            profit_margin=fmt_pct(fundamentals["profit_margin"]),
            operating_margin=fmt_pct(fundamentals["operating_margin"]),
            debt_to_equity=fmt_val(fundamentals["debt_to_equity"]),
            revenue_growth=fmt_pct(fundamentals["revenue_growth"]),
            earnings_growth=fmt_pct(fundamentals["earnings_growth"]),
            eps=fmt_val(fundamentals["eps"]),
            dividend_yield=fmt_pct(fundamentals["dividend_yield"]),
            market_cap=fmt_val(fundamentals["market_cap"]),
            beta=fmt_val(fundamentals["beta"]),
            macro_text=macro_text,
            financial_context=financial_context,
            peer_context=peers.get("summary") or "Peer comparison unavailable.",
        )

        # Earnings financial extras for the result
        fin_extras = {
            "revenue": qf.get("revenue"),
            "gross_profit": qf.get("gross_profit"),
            "operating_income": qf.get("operating_income"),
            "net_income": qf.get("net_income"),
            "ebitda": qf.get("ebitda"),
            "free_cash_flow": cf.get("free_cash_flow"),
            "operating_cash_flow": cf.get("operating_cash_flow"),
            "total_debt": bs.get("total_debt"),
            "cash_and_equivalents": bs.get("cash_and_equivalents"),
            "quarter_date": qf.get("quarter_date"),
            "company_name": ci.get("name") or yf.get("longName"),
            "sector": ci.get("sector") or yf.get("sector"),
            "industry": ci.get("industry") or yf.get("industry"),
            "next_earnings_date": next_earnings_date,
        }
        fin_extras = {k: v for k, v in fin_extras.items() if v is not None}

        try:
            llm_result = await self.llm_structured(prompt, LLMFundamentalsAnalysis)
            return FundamentalsAnalysis(
                ticker=ticker,
                macro_indicators=macro_indicators,
                fed_funds_rate=macro.get("fed_funds_rate"),
                valuation_assessment=llm_result.valuation_assessment,
                macro_assessment=llm_result.macro_assessment,
                summary=llm_result.summary,
                **{k: v for k, v in fundamentals.items() if v is not None},
                **fin_extras,
            )
        except Exception:
            return FundamentalsAnalysis(
                ticker=ticker,
                macro_indicators=macro_indicators,
                fed_funds_rate=macro.get("fed_funds_rate"),
                summary="LLM analysis unavailable. Raw data collected.",
                **{k: v for k, v in fundamentals.items() if v is not None},
                **fin_extras,
            )


fundamentals_agent = FundamentalsAgent()
