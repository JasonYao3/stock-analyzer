import asyncio
import feedparser
import httpx
import logging
from urllib.parse import quote
import urllib.request

logger = logging.getLogger(__name__)

_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
_TIMEOUT = httpx.Timeout(10.0, connect=5.0)

# Shared async HTTP/2 client — connection pooling + multiplexed streams cut
# DNS/TLS handshake cost on repeat fetches. Lazily created so test environments
# without an event loop don't error at import time.
_ASYNC_CLIENT: httpx.AsyncClient | None = None


def _get_async_client() -> httpx.AsyncClient:
    global _ASYNC_CLIENT
    if _ASYNC_CLIENT is None or _ASYNC_CLIENT.is_closed:
        _ASYNC_CLIENT = httpx.AsyncClient(
            http2=True,
            timeout=_TIMEOUT,
            headers={"User-Agent": _UA},
            follow_redirects=True,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _ASYNC_CLIENT


async def _afetch_feed(url: str) -> list:
    """Async HTTP/2 fetch + feedparser parse (parse stays sync — pure CPU, fast)."""
    try:
        client = _get_async_client()
        resp = await client.get(url)
        resp.raise_for_status()
        return feedparser.parse(resp.content).entries or []
    except Exception as e:
        logger.debug(f"RSS fetch failed {url}: {e}")
        return []


def _fetch_feed(url: str, timeout: int = 10) -> list:
    """Blocking fetch (used only by the sync fallback path for non-async callers)."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        resp = urllib.request.urlopen(req, timeout=timeout)
        return feedparser.parse(resp.read()).entries or []
    except Exception as e:
        logger.debug(f"RSS fetch failed {url}: {e}")
        return []


class NewsRSSClient:
    """Stock-specific news from Google News + Yahoo Finance RSS, fetched in parallel."""

    async def aget_stock_news(self, ticker: str, max_articles: int = 15) -> list[dict]:
        """Fetch Google + Yahoo feeds concurrently over HTTP/2."""
        search_ticker = ticker.replace(".TO", "").replace(".V", "")
        query = quote(f"{search_ticker} stock")
        google_url = (
            f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
        )
        yahoo_url = (
            f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={search_ticker}"
            "&region=US&lang=en-US"
        )

        google_entries, yahoo_entries = await asyncio.gather(
            _afetch_feed(google_url),
            _afetch_feed(yahoo_url),
        )

        articles: list[dict] = []
        for entry in google_entries[:max_articles]:
            src = entry.get("source", {})
            articles.append(
                {
                    "title": entry.get("title", ""),
                    "source": (
                        src.get("title", "Unknown")
                        if isinstance(src, dict)
                        else "Google News"
                    ),
                    "url": entry.get("link", ""),
                    "published": entry.get("published", ""),
                }
            )
        # Yahoo is filler when Google was thin (preserves prior behavior)
        if len(articles) < 3:
            remaining = max_articles - len(articles)
            for entry in yahoo_entries[:remaining]:
                articles.append(
                    {
                        "title": entry.get("title", ""),
                        "source": "Yahoo Finance",
                        "url": entry.get("link", ""),
                        "published": entry.get("published", ""),
                    }
                )
        return articles

    def get_stock_news(self, ticker: str, max_articles: int = 15) -> list[dict]:
        """Sync wrapper for non-async callers (scheduler, scripts).

        If called from inside a running event loop, falls back to sequential
        blocking fetches to avoid 'asyncio.run() cannot be called from a
        running loop' errors. Async code should call `aget_stock_news` directly.
        """
        try:
            asyncio.get_running_loop()
            in_loop = True
        except RuntimeError:
            in_loop = False

        if in_loop:
            search_ticker = ticker.replace(".TO", "").replace(".V", "")
            query = quote(f"{search_ticker} stock")
            google_url = (
                f"https://news.google.com/rss/search?q={query}"
                "&hl=en-US&gl=US&ceid=US:en"
            )
            articles: list[dict] = []
            for entry in _fetch_feed(google_url)[:max_articles]:
                src = entry.get("source", {})
                articles.append(
                    {
                        "title": entry.get("title", ""),
                        "source": (
                            src.get("title", "Unknown")
                            if isinstance(src, dict)
                            else "Google News"
                        ),
                        "url": entry.get("link", ""),
                        "published": entry.get("published", ""),
                    }
                )
            if len(articles) < 3:
                yahoo_url = (
                    f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={search_ticker}"
                    "&region=US&lang=en-US"
                )
                for entry in _fetch_feed(yahoo_url)[: max_articles - len(articles)]:
                    articles.append(
                        {
                            "title": entry.get("title", ""),
                            "source": "Yahoo Finance",
                            "url": entry.get("link", ""),
                            "published": entry.get("published", ""),
                        }
                    )
            return articles
        return asyncio.run(self.aget_stock_news(ticker, max_articles))


news_rss_client = NewsRSSClient()
