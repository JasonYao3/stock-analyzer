import asyncio
import json
import logging
import random
import time
from typing import Optional, Type
from pydantic import BaseModel
from litellm import acompletion
from app.config import settings
from app.utils.observability import record_llm_call

logger = logging.getLogger(__name__)


class LLMRouter:
    """Unified LLM interface via LiteLLM. Swap providers by changing config."""

    def __init__(self):
        self.model = settings.llm_model
        self.provider = settings.llm_provider
        self.temperature = settings.llm_temperature
        self.max_tokens = settings.llm_max_tokens
        self.timeout = settings.llm_timeout
        # Limit concurrency for local models (Ollama can only process one at a time)
        max_concurrent = (
            1 if settings.llm_provider == "ollama" else settings.llm_max_concurrent
        )
        self._semaphore = asyncio.Semaphore(max_concurrent)

        import os

        # Set provider-specific env vars for LiteLLM
        if settings.llm_provider == "ollama":
            os.environ["OLLAMA_API_BASE"] = settings.llm_base_url
        elif settings.llm_provider == "gemini" and settings.gemini_api_key:
            os.environ["GEMINI_API_KEY"] = settings.gemini_api_key
        elif settings.llm_provider == "openrouter" and settings.openrouter_api_key:
            os.environ["OPENROUTER_API_KEY"] = settings.openrouter_api_key
        elif settings.llm_provider == "anthropic" and settings.anthropic_api_key:
            os.environ["ANTHROPIC_API_KEY"] = settings.anthropic_api_key
        elif settings.llm_provider == "openai" and settings.openai_api_key:
            os.environ["OPENAI_API_KEY"] = settings.openai_api_key

    def set_model(self, provider: str, model: str):
        """Update the active model and reconfigure concurrency."""
        self.provider = provider
        self.model = model
        max_concurrent = 1 if provider == "ollama" else 5
        self._semaphore = asyncio.Semaphore(max_concurrent)
        logger.info(
            f"LLM switched to {model} (provider={provider}, concurrency={max_concurrent})"
        )

    async def completion(
        self,
        prompt: str,
        system_prompt: str = "You are a professional financial analyst. Always respond in English.",
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        json_mode: bool = False,
    ) -> str:
        """Send a prompt to the LLM and return the text response."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ]

        use_model = model or self.model
        kwargs = {
            "model": use_model,
            "messages": messages,
            "temperature": temperature or self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
            "timeout": self.timeout,
        }

        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        if settings.llm_api_key:
            kwargs["api_key"] = settings.llm_api_key

        max_retries = 4
        for attempt in range(max_retries):
            call_start = time.time()
            try:
                async with self._semaphore:
                    logger.info(f"LLM call to {use_model} (json_mode={json_mode})")
                    response = await acompletion(**kwargs)
                    content = response.choices[0].message.content
                    latency_ms = int((time.time() - call_start) * 1000)
                    # Capture token usage for observability
                    usage = getattr(response, "usage", None)
                    pt = int(getattr(usage, "prompt_tokens", 0) or 0) if usage else 0
                    ct = (
                        int(getattr(usage, "completion_tokens", 0) or 0) if usage else 0
                    )
                    record_llm_call(
                        model=use_model,
                        prompt_tokens=pt,
                        completion_tokens=ct,
                        latency_ms=latency_ms,
                        success=True,
                    )
                    logger.info(
                        f"LLM response received ({len(content)} chars, "
                        f"{pt}p+{ct}c tokens, {latency_ms}ms)"
                    )
                    return content
            except Exception as e:
                err_name = type(e).__name__
                err_str = str(e)
                # Transient: rate limits, gateway/upstream blips, timeouts, conn errors
                is_retryable = (
                    "RateLimitError" in err_name
                    or "ServiceUnavailable" in err_name
                    or "InternalServerError" in err_name
                    or "Timeout" in err_name
                    or "APIConnectionError" in err_name
                    or "APIError" in err_name
                    or any(
                        code in err_str for code in ("429", "500", "502", "503", "504")
                    )
                    or "timed out" in err_str.lower()
                    or "overloaded" in err_str.lower()
                )
                if is_retryable and attempt < max_retries - 1:
                    # Exponential backoff with full jitter (AWS architecture blog pattern).
                    # Base grows 2,4,8,16s; jitter is random in [0, base] to avoid
                    # synchronized retry storms when several concurrent calls fail together.
                    base = min(2 ** (attempt + 1), 30)
                    wait = random.uniform(0, base)
                    logger.warning(
                        f"LLM call failed ({err_name}: {err_str[:120]}), "
                        f"retrying in {wait:.1f}s (attempt {attempt + 1}/{max_retries})"
                    )
                    await asyncio.sleep(wait)
                    continue
                # Terminal failure — record before raising
                record_llm_call(
                    model=use_model,
                    prompt_tokens=0,
                    completion_tokens=0,
                    latency_ms=int((time.time() - call_start) * 1000),
                    success=False,
                    error_type=err_name,
                )
                logger.error(f"LLM completion failed: {e}")
                raise
        logger.error(f"LLM call failed after {max_retries} retries")
        raise Exception(f"LLM call failed after {max_retries} retries")

    async def structured_completion(
        self,
        prompt: str,
        output_schema: Type[BaseModel],
        system_prompt: str = "You are a professional financial analyst. Always respond in English with valid JSON.",
        model: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> BaseModel:
        """Send a prompt and parse the response into a Pydantic model.

        Retries the WHOLE completion up to 3× on parse/validation failure.
        Final retry forces temperature=0 for determinism.
        """
        from pydantic import ValidationError

        schema_json = json.dumps(output_schema.model_json_schema(), indent=2)
        full_prompt = (
            f"{prompt}\n\n"
            f"Respond with ONLY valid JSON matching this schema:\n{schema_json}\n\n"
            f"Do not include any text outside the JSON object. Respond in English only."
        )

        last_err: Optional[Exception] = None
        last_raw: str = ""
        max_parse_retries = 3

        for attempt in range(max_parse_retries):
            # On the final attempt, force determinism
            attempt_temp = 0.0 if attempt == max_parse_retries - 1 else temperature

            # Self-repair: after the first failure, include the bad output and
            # the validation error explicitly so the model corrects the exact
            # fields rather than re-rolling blindly.
            if attempt > 0 and last_err is not None:
                err_str = str(last_err)[:1500]
                repair_prompt = (
                    f"Your previous response failed JSON/schema validation.\n\n"
                    f"PREVIOUS OUTPUT:\n{last_raw[:2000]}\n\n"
                    f"VALIDATION ERROR:\n{err_str}\n\n"
                    f"Output ONLY corrected JSON matching this schema:\n{schema_json}\n\n"
                    f"Fix the SPECIFIC fields that failed. Do not change unrelated fields. "
                    f"Do not include any text outside the JSON object."
                )
                prompt_to_send = repair_prompt
            else:
                prompt_to_send = full_prompt

            try:
                raw = await self.completion(
                    prompt=prompt_to_send,
                    system_prompt=system_prompt,
                    model=model,
                    temperature=attempt_temp,
                    json_mode=True,
                )
            except Exception:
                # Network/rate-limit retries are handled inside completion().
                # If we still got here, it's terminal — don't keep looping.
                raise

            last_raw = raw

            # Strip markdown fencing
            raw = raw.strip()
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
                raw = raw.rsplit("```", 1)[0]
            raw = raw.strip()

            try:
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    # Tolerate trailing commas before } or ]
                    import re

                    cleaned = re.sub(r",(\s*[}\]])", r"\1", raw)
                    data = json.loads(cleaned)

                # Normalize list fields: LLM sometimes returns [{"point": "..."}]
                # instead of ["string"]. Flatten dicts to first string value.
                dict_list_fields = {
                    "action_plan",
                    "scenarios",
                    "memo_points",
                    "metrics_table",
                }
                for key, value in data.items():
                    if isinstance(value, list) and key not in dict_list_fields:
                        normalized = []
                        for item in value:
                            if isinstance(item, dict):
                                str_vals = [
                                    v for v in item.values() if isinstance(v, str)
                                ]
                                normalized.append(
                                    str_vals[0] if str_vals else str(item)
                                )
                            else:
                                normalized.append(item)
                        data[key] = normalized

                return output_schema.model_validate(data)

            except (json.JSONDecodeError, ValidationError) as e:
                last_err = e
                if attempt < max_parse_retries - 1:
                    logger.warning(
                        "LLM returned invalid JSON/schema (%s: %s); retrying (attempt %d/%d)",
                        type(e).__name__,
                        str(e)[:200],
                        attempt + 1,
                        max_parse_retries,
                    )
                    continue
                break

        logger.error(
            "LLM structured_completion failed after %d parse retries. Last error: %s. Raw[:500]=%r",
            max_parse_retries,
            last_err,
            last_raw[:500],
        )
        raise last_err if last_err else Exception("structured_completion failed")


# Singleton
llm_router = LLMRouter()
