from app.agents.base import BaseAgent
from app.data_sources.news_rss import news_rss_client
from app.models.schemas import NewsAnalysis, NewsArticle, LLMNewsAnalysis
from app.llm.prompts import NEWS_AGENT_PROMPT


class NewsAgent(BaseAgent):
    name = "news"
    phase = 1

    async def collect_data(self, ticker: str, **kwargs) -> dict:
        # Google + Yahoo RSS fetched in parallel via asyncio.to_thread
        articles = await news_rss_client.aget_stock_news(ticker)
        return {"articles": articles}

    async def analyze(self, ticker: str, data: dict, **kwargs) -> NewsAnalysis:
        articles = data.get("articles", [])

        if not articles:
            return NewsAnalysis(
                ticker=ticker,
                summary="No recent news articles found.",
            )

        # ── Dedup by title (case-insensitive) + recency sort ──
        # RSS feeds frequently repeat the same story across sources; the LLM
        # then over-weights whatever theme is duplicated.
        from datetime import datetime
        from email.utils import parsedate_to_datetime

        def _parse_date(s):
            if not s:
                return None
            try:
                return parsedate_to_datetime(s)
            except Exception:
                pass
            for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S"):
                try:
                    return datetime.strptime(s, fmt)
                except Exception:
                    continue
            return None

        seen_titles: set[str] = set()
        deduped: list[dict] = []
        for a in articles:
            key = (a.get("title", "") or "").strip().lower()[:80]
            if not key or key in seen_titles:
                continue
            seen_titles.add(key)
            a["_parsed_date"] = _parse_date(a.get("published"))
            deduped.append(a)

        # ── Freshness gate ──
        # Stock news older than 14 days is rarely actionable; let the LLM see
        # only fresh signal. If everything is stale, we still pass a few through
        # so the agent has something to summarize, but flag it.
        from datetime import timedelta, timezone

        now = datetime.now(timezone.utc)
        fresh_cutoff = now - timedelta(days=14)

        def _is_fresh(a: dict) -> bool:
            d = a.get("_parsed_date")
            if d is None:
                return False
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return d >= fresh_cutoff

        fresh = [a for a in deduped if _is_fresh(a)]
        stale_only = not fresh
        if stale_only:
            # Fall back to the most recent N stale items so the LLM has context
            articles = deduped
        else:
            articles = fresh

        # Recency-decayed ranking: weight = exp(-hours_old / 72) (3-day half-life).
        # A blowout from 4 weeks ago is priced in; a downgrade from yesterday is not.
        # Pick the top-N by weighted importance (capped source count = 1) instead of
        # raw recency so we surface what the market is actually trading on.
        import math as _math

        def _hours_old(a: dict) -> float:
            d = a.get("_parsed_date")
            if d is None:
                return 24 * 30  # treat unknown as a month old
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return max(0.0, (now - d).total_seconds() / 3600.0)

        for a in articles:
            hrs = _hours_old(a)
            a["_hours_old"] = hrs
            a["_recency_weight"] = _math.exp(-hrs / 72.0)  # 3d half-life

        # Sort by recency weight desc (newer + more relevant first)
        articles.sort(key=lambda x: x["_recency_weight"], reverse=True)

        # Aggregate freshness score: weighted-avg recency of the top-15 we'll feed
        # the LLM. 100 = all articles are minutes old, 0 = all are a month+ stale.
        top = articles[:15]
        if top:
            freshness_score = round(
                sum(a["_recency_weight"] for a in top) / len(top) * 100.0, 1
            )
        else:
            freshness_score = 0.0

        def _age_label(hrs: float) -> str:
            if hrs < 24:
                return f"{int(hrs)}h"
            d = hrs / 24.0
            if d < 14:
                return f"{int(d)}d"
            return f"{int(d / 7)}w"

        # Format articles for the prompt with explicit age labels so the LLM
        # naturally down-weights stale items.
        articles_text = ""
        article_models = []
        for i, a in enumerate(top, 1):
            age = _age_label(a.get("_hours_old", 0))
            articles_text += f"{i}. [{a.get('source', 'Unknown')}] ({age} ago) {a.get('title', '')}\n"
            article_models.append(
                NewsArticle(
                    title=a.get("title", ""),
                    source=a.get("source", "Unknown"),
                    url=a.get("url", ""),
                    published=a.get("published"),
                )
            )

        articles_text += (
            f"\nNews freshness score: {freshness_score}/100 "
            f"(100 = all articles minutes old, 0 = all month+ stale)."
        )

        prompt = NEWS_AGENT_PROMPT.format(ticker=ticker, articles_text=articles_text)

        try:
            llm_result = await self.llm_structured(prompt, LLMNewsAnalysis)
            summary = llm_result.summary
            if stale_only:
                summary = (
                    "[All articles >14 days old — sentiment may be stale] " + summary
                )
            return NewsAnalysis(
                ticker=ticker,
                articles=article_models,
                overall_sentiment=llm_result.overall_sentiment,
                sentiment_label=llm_result.sentiment_label,
                key_themes=llm_result.key_themes,
                notable_events=llm_result.notable_events,
                summary=summary,
            )
        except Exception:
            return NewsAnalysis(
                ticker=ticker,
                articles=article_models,
                summary=f"Found {len(articles)} articles. LLM analysis unavailable.",
            )


news_agent = NewsAgent()
