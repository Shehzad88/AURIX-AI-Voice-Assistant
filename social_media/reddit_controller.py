from .base import PlatformController, encoded_query


class RedditController(PlatformController):
    platform = "reddit"
    base_url = "https://www.reddit.com"

    def search_url(self, query: str, category: str = "all") -> str:
        return f"https://www.reddit.com/search/?q={encoded_query(query)}"
