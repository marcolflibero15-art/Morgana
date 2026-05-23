import requests
from core.tools.base import BaseTool


class NewsTool(BaseTool):

    def execute(self, payload):

        query = payload.get("query", "world")

        # placeholder API (puoi sostituire dopo)
        url = f"https://news.google.com/rss/search?q={query}"

        return {
            "status": "fetched",
            "query": query,
            "url": url
        }