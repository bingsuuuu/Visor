"""Sentiment source collectors."""
from apex.sentiment.collectors.alpaca_news import AlpacaNewsCollector
from apex.sentiment.collectors.finnhub_news import FinnhubNewsCollector
from apex.sentiment.collectors.finnhub_social import FinnhubSocialCollector
from apex.sentiment.collectors.stocktwits import StockTwitsCollector
from apex.sentiment.collectors.reddit import RedditCollector
from apex.sentiment.collectors.grok_xsearch import GrokXSearchCollector
from apex.sentiment.collectors.google_trends import GoogleTrendsCollector
from apex.sentiment.collectors.fear_greed import FearGreedCollector

__all__ = [
    "AlpacaNewsCollector",
    "FinnhubNewsCollector",
    "FinnhubSocialCollector",
    "StockTwitsCollector",
    "RedditCollector",
    "GrokXSearchCollector",
    "GoogleTrendsCollector",
    "FearGreedCollector",
]
