from .base import PlatformController, encoded_query


class TwitterController(PlatformController):
    platform = "x"
    base_url = "https://x.com"

    def search_url(self, query: str, category: str = "all") -> str:
        return f"https://x.com/search?q={encoded_query(query)}&src=typed_query"
