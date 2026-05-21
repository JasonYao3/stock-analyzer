import csv
import io
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class IBKRClient:
    """Parse IBKR portfolio CSV exports. Live ib_async connection added later."""

    def parse_portfolio_csv(self, csv_content: str) -> list[dict]:
        """Parse IBKR Activity Statement or Portfolio CSV export.

        Supports multiple IBKR export formats:
        1. Activity Statement CSV (from Reports > Activity)
        2. Portfolio CSV (from File > Export Portfolio)
        3. Flex Query CSV export

        Returns list of portfolio position dicts.
        """
        positions = []

        try:
            reader = csv.reader(io.StringIO(csv_content))
            rows = list(reader)

            if not rows:
                return []

            # Detect format by looking at headers
            header_row = None
            data_start = 0

            for i, row in enumerate(rows):
                row_str = ",".join(row).lower()
                # IBKR Activity Statement format
                if "symbol" in row_str and (
                    "quantity" in row_str or "position" in row_str
                ):
                    header_row = row
                    data_start = i + 1
                    break
                # Look for "Open Positions" section in Activity Statement
                if "open positions" in row_str:
                    # Next row with "symbol" is the header
                    continue

            if header_row is None:
                # Fallback: assume first row is header
                header_row = rows[0]
                data_start = 1

            # Normalize header names
            headers = [h.strip().lower() for h in header_row]

            # Map common IBKR column names
            col_map = {
                "symbol": self._find_col(headers, ["symbol", "ticker"]),
                "description": self._find_col(
                    headers, ["description", "name", "financial instrument"]
                ),
                "quantity": self._find_col(
                    headers, ["quantity", "position", "shares"]
                ),
                "avg_cost": self._find_col(
                    headers,
                    ["cost basis", "average cost", "avg cost", "cost price"],
                ),
                "market_price": self._find_col(
                    headers, ["close price", "market price", "current price", "price"]
                ),
                "market_value": self._find_col(
                    headers, ["market value", "value"]
                ),
                "unrealized_pnl": self._find_col(
                    headers, ["unrealized p&l", "unrealized pnl", "unrealized p/l"]
                ),
                "asset_type": self._find_col(
                    headers, ["asset class", "asset type", "type", "sec type"]
                ),
                "currency": self._find_col(headers, ["currency"]),
            }

            for row in rows[data_start:]:
                if len(row) < len(headers):
                    continue

                # Skip summary/total rows
                row_str = ",".join(row).lower()
                if "total" in row_str or row_str.strip() == "" or "---" in row_str:
                    continue

                symbol = self._get_val(row, col_map["symbol"])
                if not symbol or symbol.lower() in ("", "total"):
                    continue

                qty = self._safe_float(self._get_val(row, col_map["quantity"]))
                if qty is None or qty == 0:
                    continue

                position = {
                    "ticker": symbol.strip().upper(),
                    "name": self._get_val(row, col_map["description"]) or "",
                    "quantity": qty,
                    "avg_cost": self._safe_float(
                        self._get_val(row, col_map["avg_cost"])
                    )
                    or 0.0,
                    "asset_type": self._get_val(row, col_map["asset_type"]) or "STK",
                    "currency": self._get_val(row, col_map["currency"]) or "USD",
                }
                positions.append(position)

        except Exception as e:
            logger.error(f"IBKR CSV parse error: {e}")

        return positions

    def _find_col(self, headers: list[str], names: list[str]) -> Optional[int]:
        for name in names:
            for i, h in enumerate(headers):
                if name in h:
                    return i
        return None

    def _get_val(self, row: list[str], col_idx: Optional[int]) -> Optional[str]:
        if col_idx is None or col_idx >= len(row):
            return None
        val = row[col_idx].strip()
        return val if val else None

    def _safe_float(self, val: Optional[str]) -> Optional[float]:
        if not val:
            return None
        try:
            # Remove commas and currency symbols
            cleaned = val.replace(",", "").replace("$", "").replace("(", "-").replace(")", "")
            return float(cleaned)
        except (ValueError, TypeError):
            return None


ibkr_client = IBKRClient()
