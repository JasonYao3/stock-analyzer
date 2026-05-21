import logging
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.db_models import AppSettings
from app.models.schemas import SettingsUpdate
from app.config import settings as app_config

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
async def get_settings(db: AsyncSession = Depends(get_db)):
    """Get current application settings."""
    return {
        "llm_provider": app_config.llm_provider,
        "llm_model": app_config.llm_model,
        "llm_base_url": app_config.llm_base_url,
        "alpha_vantage_key_set": bool(app_config.alpha_vantage_key),
        "fred_api_key_set": bool(app_config.fred_api_key),
        "reddit_configured": bool(app_config.reddit_client_id),
        "scheduler_enabled": app_config.scheduler_enabled,
        "scheduler_interval_hours": app_config.scheduler_interval_hours,
        "scheduler_market_hours_only": app_config.scheduler_market_hours_only,
        "ibkr_mode": app_config.ibkr_mode,
        "ibkr_port": app_config.ibkr_port,
        # accuracy_samples == summary/research self-consistency N. Mirror both.
        "accuracy_samples": max(
            app_config.summary_samples, app_config.research_samples
        ),
    }


@router.put("")
async def update_settings(updates: SettingsUpdate, db: AsyncSession = Depends(get_db)):
    """Update application settings. Changes are persisted to the database."""
    updated = {}

    for key, value in updates.model_dump(exclude_none=True).items():
        # Save to database for persistence
        result = await db.execute(select(AppSettings).where(AppSettings.key == key))
        setting = result.scalar_one_or_none()

        if setting:
            setting.value = str(value)
        else:
            setting = AppSettings(key=key, value=str(value))
            db.add(setting)

        updated[key] = value

    await db.commit()

    # Live-switch the LLM model if provider/model changed
    if "llm_provider" in updated or "llm_model" in updated:
        from app.llm.router import llm_router

        new_provider = updated.get("llm_provider", llm_router.provider)
        new_model = updated.get("llm_model", llm_router.model)
        llm_router.set_model(new_provider, new_model)

    # Live-apply accuracy mode (flips both self-consistency knobs in-process).
    # 1 = off, 3 = recommended on. Clamp to [1, 5] — beyond 5 is wasted spend.
    if "accuracy_samples" in updated:
        n = max(1, min(5, int(updated["accuracy_samples"])))
        app_config.summary_samples = n
        app_config.research_samples = n
        updated["accuracy_samples"] = n

    return {
        "message": "Settings updated and applied.",
        "updated": updated,
    }


@router.post("/test")
async def test_llm(payload: dict | None = None):
    """Send a tiny ping to validate the current (or supplied) LLM credentials."""
    from app.llm.router import llm_router
    import time

    provider = (payload or {}).get("provider")
    model = (payload or {}).get("model")

    saved_provider, saved_model = llm_router.provider, llm_router.model
    try:
        if provider and model:
            llm_router.set_model(provider, model)
        start = time.time()
        text = await llm_router.completion(
            prompt="Respond with the single word: pong",
            system_prompt="You are a connectivity probe. Reply with exactly one word.",
            max_tokens=8,
        )
        elapsed_ms = int((time.time() - start) * 1000)
        return {
            "ok": True,
            "model": llm_router.model,
            "provider": llm_router.provider,
            "elapsed_ms": elapsed_ms,
            "reply": (text or "").strip()[:80],
        }
    except Exception as e:
        return {
            "ok": False,
            "model": llm_router.model,
            "provider": llm_router.provider,
            "error": f"{type(e).__name__}: {str(e)[:300]}",
        }
    finally:
        # Restore original if we temporarily swapped
        if (
            provider
            and model
            and (
                saved_provider != llm_router.provider or saved_model != llm_router.model
            )
        ):
            llm_router.set_model(saved_provider, saved_model)
