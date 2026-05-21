import asyncio
from app.agents.base import BaseAgent
from app.data_sources.reddit import reddit_client
from app.models.schemas import SocialAnalysis, RedditPost
from app.llm.prompts import SOCIAL_AGENT_PROMPT


class SocialAgent(BaseAgent):
    name = "social"
    phase = 1

    async def collect_data(self, ticker: str, **kwargs) -> dict:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None, reddit_client.get_stock_sentiment, ticker
        )
        return result

    async def analyze(self, ticker: str, data: dict, **kwargs) -> SocialAnalysis:
        posts = data.get("posts", [])
        total_mentions = data.get("total_mentions", 0)

        if not posts:
            return SocialAnalysis(
                ticker=ticker,
                summary="No Reddit discussions found. Social data unavailable.",
            )

        # Format posts for the prompt
        posts_text = ""
        post_models = []
        for i, p in enumerate(posts[:15], 1):
            posts_text += (
                f"{i}. [r/{p.get('subreddit', '')}] {p.get('title', '')}\n"
                f"   Score: {p.get('score', 0)} | Comments: {p.get('num_comments', 0)}\n"
            )
            if p.get("selftext"):
                posts_text += f"   Preview: {p['selftext'][:200]}...\n"
            posts_text += "\n"

            post_models.append(
                RedditPost(
                    title=p.get("title", ""),
                    subreddit=p.get("subreddit", ""),
                    score=p.get("score", 0),
                    num_comments=p.get("num_comments", 0),
                    url=p.get("url", ""),
                )
            )

        prompt = SOCIAL_AGENT_PROMPT.format(
            ticker=ticker,
            posts_text=posts_text,
            total_mentions=total_mentions,
        )

        try:
            result = await self.llm_structured(prompt, SocialAnalysis)
            result.ticker = ticker
            result.posts = post_models
            result.total_mentions = total_mentions
            return result
        except Exception:
            return SocialAnalysis(
                ticker=ticker,
                total_mentions=total_mentions,
                posts=post_models,
                summary=f"Found {total_mentions} mentions. LLM analysis unavailable.",
            )


social_agent = SocialAgent()
