import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from app.config import settings
from app.database import async_session

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


async def scheduled_portfolio_analysis():
    """Scheduled task: run analysis for all portfolio holdings."""
    from app.orchestrator import run_portfolio_analysis

    logger.info("Scheduled portfolio analysis starting...")
    async with async_session() as db:
        try:
            reports = await run_portfolio_analysis(db)
            logger.info(f"Scheduled analysis completed for {len(reports)} stocks")
        except Exception as e:
            logger.error(f"Scheduled analysis failed: {e}")


async def scheduled_backtest_evaluation():
    """Scheduled task: fill realized-return columns on old recommendation runs."""
    from app.utils.evaluator import evaluate_pending_runs
    from app.utils.calibration import invalidate_cache

    logger.info("Scheduled backtest evaluation starting...")
    try:
        summary = await evaluate_pending_runs()
        invalidate_cache()  # priors are stale after new realized data arrives
        logger.info(f"Backtest evaluation: {summary}")
    except Exception as e:
        logger.error(f"Backtest evaluation failed: {e}")


def start_scheduler():
    """Start the APScheduler with configured interval."""
    if not settings.scheduler_enabled:
        logger.info("Scheduler disabled")
        return

    scheduler.add_job(
        scheduled_portfolio_analysis,
        trigger=IntervalTrigger(hours=settings.scheduler_interval_hours),
        id="portfolio_analysis",
        name="Portfolio Analysis",
        replace_existing=True,
    )

    # Nightly backtest evaluator: cheap (yfinance only, no LLM), idempotent.
    # Runs every 24h; fills realized 30d/90d columns on old recommendation runs.
    scheduler.add_job(
        scheduled_backtest_evaluation,
        trigger=IntervalTrigger(hours=24),
        id="backtest_evaluation",
        name="Backtest Evaluation",
        replace_existing=True,
    )

    scheduler.start()
    logger.info(f"Scheduler started: every {settings.scheduler_interval_hours} hours")


def stop_scheduler():
    """Stop the scheduler gracefully."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
