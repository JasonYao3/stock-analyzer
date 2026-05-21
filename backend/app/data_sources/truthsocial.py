import feedparser
import logging
from urllib.parse import quote

logger = logging.getLogger(__name__)


class TruthSocialClient:
    """Fetch Trump's recent posts/statements from public RSS sources."""

    # Primary: Google News RSS filtered to Trump's economic/market statements
    GOOGLE_NEWS_QUERIES = [
        "Trump tariff stock market",
        "Trump economy trade policy",
        "Trump Truth Social post market",
    ]

    def get_presidential_posts(self, max_posts: int = 20) -> list[dict]:
        """Fetch recent Trump posts/statements relevant to markets."""
        posts = []
        seen_titles = set()

        for query in self.GOOGLE_NEWS_QUERIES:
            try:
                encoded = quote(query)
                url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
                feed = feedparser.parse(url)

                for entry in feed.entries[:8]:
                    title = entry.get("title", "")
                    # Deduplicate by title similarity
                    title_key = title.lower()[:60]
                    if title_key in seen_titles:
                        continue
                    seen_titles.add(title_key)

                    published = entry.get("published", "")
                    source = entry.get("source", {})
                    source_name = (
                        source.get("title", "Unknown")
                        if isinstance(source, dict)
                        else "Google News"
                    )

                    posts.append(
                        {
                            "title": title,
                            "source": source_name,
                            "url": entry.get("link", ""),
                            "published": published,
                            "query": query,
                        }
                    )
            except Exception as e:
                logger.error(f"Google News RSS error for '{query}': {e}")

        # Sort by recency (published field)
        posts.sort(key=lambda x: x.get("published", ""), reverse=True)
        return posts[:max_posts]


truthsocial_client = TruthSocialClient()
