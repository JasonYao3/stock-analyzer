import asyncio
import logging
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.database import get_db
from app.models.db_models import Portfolio, AnalysisRun
from app.models.schemas import PortfolioCreate, PortfolioUpdate, PortfolioResponse
from app.data_sources.ibkr import ibkr_client
from app.data_sources.yfinance_client import yfinance_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


@router.get("", response_model=list[PortfolioResponse])
async def get_portfolio(db: AsyncSession = Depends(get_db)):
    """Get all portfolio holdings with live prices and latest analysis scores."""
    result = await db.execute(select(Portfolio).order_by(Portfolio.ticker))
    holdings = result.scalars().all()

    if not holdings:
        return []

    # Fetch live prices in one batch
    tickers = [h.ticker for h in holdings]
    loop = asyncio.get_event_loop()
    prices = await loop.run_in_executor(None, yfinance_client.get_batch_prices, tickers)

    # Auto-fill missing sectors from yfinance
    needs_sector = [h for h in holdings if not h.sector]
    if needs_sector:
        for h in needs_sector:
            try:
                info = await loop.run_in_executor(
                    None, yfinance_client.get_stock_info, h.ticker
                )
                sector = info.get("sector")
                if sector:
                    h.sector = sector
            except Exception:
                pass
        if needs_sector:
            await db.commit()

    # Fetch latest analysis scores for each ticker
    latest_analyses = {}
    for ticker in tickers:
        run_result = await db.execute(
            select(AnalysisRun)
            .where(AnalysisRun.ticker == ticker, AnalysisRun.status == "completed")
            .order_by(desc(AnalysisRun.created_at))
            .limit(1)
        )
        run = run_result.scalar_one_or_none()
        if run:
            latest_analyses[ticker] = run

    responses = []
    for h in holdings:
        price = prices.get(h.ticker)
        market_value = round(price * h.quantity, 2) if price and h.quantity else None
        unrealized_pnl = None
        unrealized_pnl_pct = None
        if price and h.quantity and h.avg_cost:
            unrealized_pnl = round((price - h.avg_cost) * h.quantity, 2)
            if h.avg_cost > 0:
                unrealized_pnl_pct = round(((price - h.avg_cost) / h.avg_cost) * 100, 2)

        analysis = latest_analyses.get(h.ticker)
        latest_score = analysis.overall_score if analysis else None
        latest_rec = analysis.recommendation if analysis else None

        responses.append(
            PortfolioResponse(
                id=h.id,
                ticker=h.ticker,
                name=h.name,
                quantity=h.quantity,
                avg_cost=h.avg_cost,
                asset_type=h.asset_type,
                currency=h.currency,
                sector=h.sector,
                notes=h.notes,
                added_at=str(h.created_at) if h.created_at else None,
                current_price=price,
                market_value=market_value,
                unrealized_pnl=unrealized_pnl,
                unrealized_pnl_pct=unrealized_pnl_pct,
                latest_score=latest_score,
                latest_recommendation=latest_rec,
            )
        )
    return responses


@router.post("", response_model=PortfolioResponse)
async def add_holding(holding: PortfolioCreate, db: AsyncSession = Depends(get_db)):
    """Add or update a portfolio holding."""
    ticker = holding.ticker.upper().strip()

    # Auto-fetch sector if not provided
    sector = holding.sector
    if not sector:
        try:
            loop = asyncio.get_event_loop()
            info = await loop.run_in_executor(
                None, yfinance_client.get_stock_info, ticker
            )
            sector = info.get("sector")
        except Exception:
            pass

    # Check if ticker already exists
    result = await db.execute(select(Portfolio).where(Portfolio.ticker == ticker))
    existing = result.scalar_one_or_none()

    if existing:
        existing.quantity = holding.quantity
        existing.avg_cost = holding.avg_cost
        existing.name = holding.name or existing.name
        existing.asset_type = holding.asset_type
        existing.currency = holding.currency
        existing.sector = sector or existing.sector
        existing.notes = holding.notes
        await db.commit()
        await db.refresh(existing)
        return PortfolioResponse(
            id=existing.id,
            ticker=existing.ticker,
            name=existing.name,
            quantity=existing.quantity,
            avg_cost=existing.avg_cost,
            asset_type=existing.asset_type,
            currency=existing.currency,
            sector=existing.sector,
            notes=existing.notes,
            added_at=str(existing.created_at) if existing.created_at else None,
        )

    new_holding = Portfolio(
        ticker=ticker,
        name=holding.name,
        quantity=holding.quantity,
        avg_cost=holding.avg_cost,
        asset_type=holding.asset_type,
        currency=holding.currency,
        sector=sector,
        notes=holding.notes,
    )
    db.add(new_holding)
    await db.commit()
    await db.refresh(new_holding)

    return PortfolioResponse(
        id=new_holding.id,
        ticker=new_holding.ticker,
        name=new_holding.name,
        quantity=new_holding.quantity,
        avg_cost=new_holding.avg_cost,
        asset_type=new_holding.asset_type,
        currency=new_holding.currency,
        sector=new_holding.sector,
        notes=new_holding.notes,
        added_at=str(new_holding.created_at) if new_holding.created_at else None,
    )


@router.patch("/{holding_id}", response_model=PortfolioResponse)
async def update_holding(
    holding_id: int, updates: PortfolioUpdate, db: AsyncSession = Depends(get_db)
):
    """Partially update a portfolio holding."""
    result = await db.execute(select(Portfolio).where(Portfolio.id == holding_id))
    holding = result.scalar_one_or_none()
    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found")

    for field, value in updates.model_dump(exclude_unset=True).items():
        setattr(holding, field, value)

    await db.commit()
    await db.refresh(holding)

    return PortfolioResponse(
        id=holding.id,
        ticker=holding.ticker,
        name=holding.name,
        quantity=holding.quantity,
        avg_cost=holding.avg_cost,
        asset_type=holding.asset_type,
        currency=holding.currency,
        sector=holding.sector,
        notes=holding.notes,
        added_at=str(holding.created_at) if holding.created_at else None,
    )


@router.delete("/{holding_id}")
async def delete_holding(holding_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a portfolio holding."""
    result = await db.execute(select(Portfolio).where(Portfolio.id == holding_id))
    holding = result.scalar_one_or_none()

    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found")

    await db.delete(holding)
    await db.commit()
    return {"message": f"Deleted {holding.ticker}"}


@router.post("/import-csv")
async def import_csv(file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    """Import portfolio from IBKR CSV export."""
    if not file.filename or not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a CSV file")

    content = await file.read()
    csv_text = content.decode("utf-8")

    positions = ibkr_client.parse_portfolio_csv(csv_text)

    if not positions:
        raise HTTPException(
            status_code=400,
            detail="Could not parse any positions from the CSV. Check the format.",
        )

    imported = []
    for pos in positions:
        ticker = pos["ticker"].upper()

        # Upsert
        result = await db.execute(select(Portfolio).where(Portfolio.ticker == ticker))
        existing = result.scalar_one_or_none()

        if existing:
            existing.quantity = pos["quantity"]
            existing.avg_cost = pos["avg_cost"]
            existing.name = pos.get("name") or existing.name
            existing.asset_type = pos.get("asset_type", "STK")
            existing.currency = pos.get("currency", "USD")
        else:
            new_holding = Portfolio(
                ticker=ticker,
                name=pos.get("name"),
                quantity=pos["quantity"],
                avg_cost=pos["avg_cost"],
                asset_type=pos.get("asset_type", "STK"),
                currency=pos.get("currency", "USD"),
            )
            db.add(new_holding)

        imported.append(ticker)

    await db.commit()

    return {
        "message": f"Imported {len(imported)} positions",
        "tickers": imported,
    }


@router.get("/risk")
async def get_portfolio_risk(
    lookback_days: int = 90,
    correlation_threshold: float = 0.85,
    db: AsyncSession = Depends(get_db),
):
    """Portfolio-level risk: weighted beta, sector concentration vs SPY,
    pairwise return correlations (redundant exposure), and 95% 1d VaR.

    Per-ticker recommendations miss aggregate risk — owning 8 GPU names
    is one trade, not eight.
    """
    from app.utils.portfolio_risk import compute_portfolio_risk

    if lookback_days < 30 or lookback_days > 365:
        raise HTTPException(400, "lookback_days must be between 30 and 365")
    if not 0.5 <= correlation_threshold <= 0.99:
        raise HTTPException(400, "correlation_threshold must be 0.50-0.99")

    result = await db.execute(select(Portfolio).order_by(Portfolio.ticker))
    rows = result.scalars().all()
    holdings = [
        {"ticker": r.ticker, "quantity": r.quantity, "avg_cost": r.avg_cost}
        for r in rows
    ]

    loop = asyncio.get_event_loop()
    risk = await loop.run_in_executor(
        None,
        lambda: compute_portfolio_risk(
            holdings,
            lookback_days=lookback_days,
            correlation_threshold=correlation_threshold,
        ),
    )
    return risk
