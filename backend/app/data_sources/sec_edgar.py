"""SEC EDGAR data source for fetching company filings (10-Q, 10-K, 8-K)."""

import asyncio
import logging
from typing import Optional
import httpx

logger = logging.getLogger(__name__)

# SEC EDGAR requires a User-Agent header identifying the requester
EDGAR_HEADERS = {
    "User-Agent": "StockAnalyzer admin@stock-analyzer.local",
    "Accept": "application/json",
}
EDGAR_BASE = "https://efts.sec.gov/LATEST"
EDGAR_COMPANY = "https://data.sec.gov"


class SECEdgarClient:
    """Fetch recent SEC filings metadata and content via EDGAR full-text search."""

    async def get_cik(self, ticker: str) -> Optional[str]:
        """Resolve ticker to CIK number."""
        # Use the company tickers endpoint instead
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(
                    "https://www.sec.gov/files/company_tickers.json",
                    headers=EDGAR_HEADERS,
                )
                resp.raise_for_status()
                data = resp.json()
                clean = ticker.upper().replace(".TO", "").replace(".V", "")
                for entry in data.values():
                    if entry.get("ticker", "").upper() == clean:
                        cik = str(entry["cik_str"]).zfill(10)
                        return cik
        except Exception as e:
            logger.error(f"CIK lookup failed for {ticker}: {e}")
        return None

    async def get_recent_filings(
        self, ticker: str, form_types: list[str] = None, limit: int = 5
    ) -> list[dict]:
        """Get recent SEC filings for a ticker."""
        if form_types is None:
            form_types = ["10-Q", "10-K", "8-K"]

        cik = await self.get_cik(ticker)
        if not cik:
            logger.warning(f"No CIK found for {ticker}, trying EDGAR full-text search")
            return await self._search_filings(ticker, form_types, limit)

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                url = f"{EDGAR_COMPANY}/submissions/CIK{cik}.json"
                resp = await client.get(url, headers=EDGAR_HEADERS)
                resp.raise_for_status()
                data = resp.json()

                filings = []
                recent = data.get("filings", {}).get("recent", {})
                forms = recent.get("form", [])
                dates = recent.get("filingDate", [])
                accessions = recent.get("accessionNumber", [])
                primary_docs = recent.get("primaryDocument", [])
                descriptions = recent.get("primaryDocDescription", [])

                for i in range(min(len(forms), 50)):
                    if forms[i] in form_types:
                        acc_clean = accessions[i].replace("-", "")
                        filing_url = (
                            f"https://www.sec.gov/Archives/edgar/data/"
                            f"{cik.lstrip('0')}/{acc_clean}/{primary_docs[i]}"
                        )
                        filings.append(
                            {
                                "form_type": forms[i],
                                "filing_date": dates[i],
                                "accession_number": accessions[i],
                                "url": filing_url,
                                "description": (
                                    descriptions[i] if i < len(descriptions) else ""
                                ),
                            }
                        )
                        if len(filings) >= limit:
                            break

                return filings

        except Exception as e:
            logger.error(f"EDGAR filing fetch failed for {ticker}: {e}")
            return []

    async def _search_filings(
        self, ticker: str, form_types: list[str], limit: int
    ) -> list[dict]:
        """Fallback: use EDGAR full-text search API."""
        clean = ticker.upper().replace(".TO", "").replace(".V", "")
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(
                    f"{EDGAR_BASE}/search-index",
                    params={
                        "q": f'"{clean}"',
                        "forms": ",".join(form_types),
                    },
                    headers=EDGAR_HEADERS,
                )
                resp.raise_for_status()
                data = resp.json()
                hits = data.get("hits", {}).get("hits", [])
                filings = []
                for hit in hits[:limit]:
                    src = hit.get("_source", {})
                    filings.append(
                        {
                            "form_type": src.get("form_type", ""),
                            "filing_date": src.get("file_date", ""),
                            "url": f"https://www.sec.gov/Archives/edgar/data/{src.get('entity_id', '')}/{src.get('file_num', '')}",
                            "description": (
                                src.get("display_names", [""])[0]
                                if src.get("display_names")
                                else ""
                            ),
                        }
                    )
                return filings
        except Exception as e:
            logger.error(f"EDGAR search failed for {ticker}: {e}")
            return []

    async def get_earnings_data(self, ticker: str) -> dict:
        """Get earnings data from yfinance (earnings history, financials, calendar)."""
        import yfinance as yf

        loop = asyncio.get_event_loop()
        try:

            def _fetch():
                stock = yf.Ticker(ticker)
                result = {}

                # Quarterly financials
                try:
                    qf = stock.quarterly_financials
                    if qf is not None and not qf.empty:
                        latest_q = qf.iloc[:, 0]  # Most recent quarter
                        prev_year_q = qf.iloc[:, 3] if qf.shape[1] > 3 else None

                        result["quarterly_financials"] = {
                            "revenue": self._safe_val(latest_q, "Total Revenue"),
                            "gross_profit": self._safe_val(latest_q, "Gross Profit"),
                            "operating_income": self._safe_val(
                                latest_q, "Operating Income"
                            ),
                            "net_income": self._safe_val(latest_q, "Net Income"),
                            "ebitda": self._safe_val(latest_q, "EBITDA"),
                            "quarter_date": (
                                str(qf.columns[0].date())
                                if hasattr(qf.columns[0], "date")
                                else str(qf.columns[0])
                            ),
                        }
                        if prev_year_q is not None:
                            result["yoy_comparison"] = {
                                "revenue_prev_year": self._safe_val(
                                    prev_year_q, "Total Revenue"
                                ),
                                "net_income_prev_year": self._safe_val(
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
                            "total_assets": self._safe_val(latest, "Total Assets"),
                            "total_debt": self._safe_val(latest, "Total Debt"),
                            "cash_and_equivalents": self._safe_val(
                                latest, "Cash And Cash Equivalents"
                            ),
                            "total_equity": self._safe_val(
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
                            "operating_cash_flow": self._safe_val(
                                latest, "Operating Cash Flow"
                            ),
                            "free_cash_flow": self._safe_val(latest, "Free Cash Flow"),
                            "capex": self._safe_val(latest, "Capital Expenditure"),
                        }
                except Exception:
                    pass

                # Earnings history
                try:
                    eh = stock.earnings_history
                    if eh is not None and not eh.empty:
                        recent = eh.tail(4).to_dict(orient="records")
                        result["earnings_history"] = recent
                except Exception:
                    pass

                # Earnings dates / calendar
                try:
                    cal = stock.calendar
                    if cal is not None:
                        if isinstance(cal, dict):
                            result["earnings_calendar"] = cal
                        else:
                            result["earnings_calendar"] = cal.to_dict()
                except Exception:
                    pass

                # Company info for business model context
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

                return result

            return await loop.run_in_executor(None, _fetch)
        except Exception as e:
            logger.error(f"Earnings data fetch failed for {ticker}: {e}")
            return {}

    def _safe_val(self, series, key):
        """Safely extract a value from a pandas Series."""
        try:
            if key in series.index:
                val = series[key]
                if val is not None and str(val) != "nan":
                    return float(val)
        except Exception:
            pass
        return None

    async def get_recent_8k_filings(self, ticker: str, days: int = 14) -> dict:
        """Prompt-safe summary of 8-K material-event filings in last N days.

        8-K item codes carry real signal — 4.02 (non-reliance on prior
        financials) is a classic restatement red flag; 5.02 (officer change)
        often precedes strategic shifts; 2.01/1.01 are M&A. We surface them
        with plain-English labels and a hard red-flag/high-signal classifier.
        """
        from datetime import datetime, timedelta

        ITEM_LABELS = {
            "1.01": "material agreement entered",
            "1.02": "material agreement terminated",
            "2.01": "acquisition / disposition",
            "2.02": "earnings release",
            "2.05": "exit / disposal costs",
            "3.01": "delisting / listing-rule failure",
            "4.01": "auditor change",
            "4.02": "non-reliance on prior financials (restatement)",
            "5.02": "officer / director change",
            "5.07": "shareholder vote results",
            "7.01": "Reg FD disclosure",
            "8.01": "other material event",
            "9.01": "financial statements & exhibits",
        }
        RED_FLAG_ITEMS = {"3.01", "4.01", "4.02"}
        HIGH_SIGNAL_ITEMS = {"1.01", "1.02", "2.01", "5.02"}

        empty = {
            "filings": [],
            "has_red_flag": False,
            "has_high_signal": False,
            "summary": f"No 8-K filings in the last {days} days.",
        }

        cik = await self.get_cik(ticker)
        if not cik:
            empty["summary"] = "8-K monitor unavailable (CIK not found)."
            return empty

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                url = f"{EDGAR_COMPANY}/submissions/CIK{cik}.json"
                resp = await client.get(url, headers=EDGAR_HEADERS)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:
            logger.debug(f"[edgar] 8-K fetch failed for {ticker}: {e}")
            empty["summary"] = "8-K monitor unavailable (SEC EDGAR error)."
            return empty

        recent = data.get("filings", {}).get("recent", {}) or {}
        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        items_list = recent.get("items", [])  # comma-separated per filing
        accessions = recent.get("accessionNumber", [])

        cutoff = datetime.utcnow().date() - timedelta(days=days)
        filings: list[dict] = []
        for i, form in enumerate(forms):
            if form != "8-K":
                continue
            try:
                fd = datetime.strptime(dates[i], "%Y-%m-%d").date()
            except (ValueError, IndexError):
                continue
            if fd < cutoff:
                continue
            raw_items = items_list[i] if i < len(items_list) else ""
            items = [it.strip() for it in (raw_items or "").split(",") if it.strip()]
            labels = [ITEM_LABELS.get(it, it) for it in items]
            has_red = any(it in RED_FLAG_ITEMS for it in items)
            has_high = any(it in HIGH_SIGNAL_ITEMS for it in items)
            acc_clean = accessions[i].replace("-", "") if i < len(accessions) else ""
            filing_url = (
                f"https://www.sec.gov/Archives/edgar/data/"
                f"{cik.lstrip('0')}/{acc_clean}/"
                if acc_clean
                else ""
            )
            filings.append(
                {
                    "date": fd.isoformat(),
                    "items": items,
                    "labels": labels,
                    "has_red_flag": has_red,
                    "has_high_signal": has_high,
                    "url": filing_url,
                }
            )

        if not filings:
            return empty

        has_red = any(f["has_red_flag"] for f in filings)
        has_high = any(f["has_high_signal"] for f in filings)

        # Cap at 5 filings to keep prompt tight
        lines = []
        for f in filings[:5]:
            lbls = ", ".join(f["labels"]) if f["labels"] else "no items listed"
            lines.append(f"{f['date']} → {lbls}")
        warning = ""
        if has_red:
            warning = " RED-FLAG item (restatement / delisting / auditor change)"
        elif has_high:
            warning = " HIGH-SIGNAL item (M&A, exec change, material agreement)"
        summary = (
            f"{len(filings)} 8-K filing(s) in last {days}d: "
            + "; ".join(lines)
            + warning
        )

        return {
            "filings": filings,
            "has_red_flag": has_red,
            "has_high_signal": has_high,
            "summary": summary,
        }


sec_edgar_client = SECEdgarClient()
