from .base import PlatformController, encoded_query


class TikTokController(PlatformController):
    platform = "tiktok"
    base_url = "https://www.tiktok.com"

    def search_url(self, query: str, category: str = "all") -> str:
        return f"https://www.tiktok.com/search?q={encoded_query(query)}"
