import logging
from app.config import settings

logger = logging.getLogger(__name__)


class RedditClient:
    """Stock sentiment from Reddit via PRAW."""

    def __init__(self):
        self._reddit = None
        self.subreddits = ["stocks", "wallstreetbets", "investing"]

    def _get_reddit(self):
        if self._reddit is None:
            if not settings.reddit_client_id or not settings.reddit_client_secret:
                return None
            try:
                import praw

                self._reddit = praw.Reddit(
                    client_id=settings.reddit_client_id,
                    client_secret=settings.reddit_client_secret,
                    user_agent=settings.reddit_user_agent,
                )
            except Exception as e:
                logger.error(f"Reddit connection error: {e}")
                return None
        return self._reddit

    def get_stock_sentiment(self, ticker: str, max_posts: int = 20) -> dict:
        """Search Reddit for ticker mentions and return posts."""
        reddit = self._get_reddit()
        if not reddit:
            logger.warning("Reddit not configured, skipping social analysis")
            return {"posts": [], "total_mentions": 0}

        posts = []
        total_mentions = 0

        for sub_name in self.subreddits:
            try:
                subreddit = reddit.subreddit(sub_name)
                # Search for ticker symbol
                search_results = subreddit.search(
                    f"${ticker} OR {ticker}",
                    sort="relevance",
                    time_filter="week",
                    limit=max_posts // len(self.subreddits),
                )
                for post in search_results:
                    total_mentions += 1
                    posts.append(
                        {
                            "title": post.title,
                            "subreddit": sub_name,
                            "score": post.score,
                            "num_comments": post.num_comments,
                            "url": f"https://reddit.com{post.permalink}",
                            "created_utc": post.created_utc,
                            "selftext": (post.selftext[:500] if post.selftext else ""),
                        }
                    )
            except Exception as e:
                logger.error(f"Reddit error for r/{sub_name}: {e}")

        # Sort by score descending
        posts.sort(key=lambda x: x.get("score", 0), reverse=True)
        return {"posts": posts[:max_posts], "total_mentions": total_mentions}


reddit_client = RedditClient()
