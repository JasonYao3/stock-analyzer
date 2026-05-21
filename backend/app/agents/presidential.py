import asyncio
from app.agents.base import BaseAgent
from app.data_sources.truthsocial import truthsocial_client
from app.models.schemas import (
    PresidentialSentiment,
    PresidentialPost,
    LLMPresidentialSentiment,
)
from app.llm.prompts import PRESIDENTIAL_SENTIMENT_PROMPT


class PresidentialAgent(BaseAgent):
    name = "presidential"
    phase = 1

    async def collect_data(self, ticker: str, **kwargs) -> dict:
        loop = asyncio.get_event_loop()
        posts = await loop.run_in_executor(
            None, truthsocial_client.get_presidential_posts
        )
        sector = kwargs.get("sector", "Unknown")
        return {"posts": posts, "sector": sector}

    async def analyze(self, ticker: str, data: dict, **kwargs) -> PresidentialSentiment:
        posts = data.get("posts", [])
        sector = data.get("sector", "Unknown")

        if not posts:
            return PresidentialSentiment(
                ticker=ticker,
                summary="No recent presidential statements found.",
            )

        posts_text = ""
        post_models = []
        for i, p in enumerate(posts[:15], 1):
            posts_text += (
                f"{i}. [{p.get('source', 'Unknown')}] {p.get('title', '')}\n"
                f"   Published: {p.get('published', 'Unknown')}\n\n"
            )
            post_models.append(
                PresidentialPost(
                    title=p.get("title", ""),
                    source=p.get("source", "Unknown"),
                    url=p.get("url", ""),
                    published=p.get("published"),
                )
            )

        prompt = PRESIDENTIAL_SENTIMENT_PROMPT.format(
            ticker=ticker,
            posts_text=posts_text,
            sector=sector,
        )

        try:
            llm_result = await self.llm_structured(prompt, LLMPresidentialSentiment)
            return PresidentialSentiment(
                ticker=ticker,
                total_posts=len(post_models),
                posts=post_models,
                sentiment_score=llm_result.sentiment_score,
                sentiment_label=llm_result.sentiment_label,
                market_impact=llm_result.market_impact,
                key_topics=llm_result.key_topics,
                tariff_mentions=llm_result.tariff_mentions,
                sector_impacts=llm_result.sector_impacts,
                summary=llm_result.summary,
            )
        except Exception:
            return PresidentialSentiment(
                ticker=ticker,
                total_posts=len(post_models),
                posts=post_models,
                summary=f"Found {len(post_models)} presidential statements. LLM analysis unavailable.",
            )


presidential_agent = PresidentialAgent()
