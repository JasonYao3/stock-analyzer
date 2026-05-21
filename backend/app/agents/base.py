import time
import logging
from abc import ABC, abstractmethod
from typing import Type
from pydantic import BaseModel
from app.llm.router import llm_router
from app.utils.observability import set_current_agent, reset_current_agent

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """Base class for all analysis agents."""

    name: str = "base"
    phase: int = 0

    @abstractmethod
    async def collect_data(self, ticker: str, **kwargs) -> dict:
        """Collect raw data from data sources. Returns a dict of raw data."""
        ...

    @abstractmethod
    async def analyze(self, ticker: str, data: dict, **kwargs) -> BaseModel:
        """Analyze data using LLM and return a typed Pydantic model."""
        ...

    async def run(self, ticker: str, **kwargs) -> BaseModel:
        """Run the full agent pipeline: collect data → analyze → return typed output."""
        start_time = time.time()
        logger.info(f"[{self.name}] Starting for {ticker}")
        # Attribute any LLM calls made within this agent (and async tasks
        # spawned from it, since ContextVars propagate through await) to
        # this agent for the observability dashboard.
        token = set_current_agent(self.name)
        try:
            data = await self.collect_data(ticker, **kwargs)
            result = await self.analyze(ticker, data, **kwargs)
            elapsed = int((time.time() - start_time) * 1000)
            logger.info(f"[{self.name}] Completed for {ticker} in {elapsed}ms")
            return result
        except Exception as e:
            logger.error(f"[{self.name}] Failed for {ticker}: {e}")
            raise
        finally:
            reset_current_agent(token)

    async def llm_completion(self, prompt: str, **kwargs) -> str:
        """Send prompt to LLM and return raw text."""
        return await llm_router.completion(prompt, **kwargs)

    async def llm_structured(
        self, prompt: str, output_schema: Type[BaseModel], **kwargs
    ) -> BaseModel:
        """Send prompt to LLM and return parsed Pydantic model."""
        return await llm_router.structured_completion(prompt, output_schema, **kwargs)
