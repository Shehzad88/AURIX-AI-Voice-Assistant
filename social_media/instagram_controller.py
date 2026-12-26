from .base import PlatformController, encoded_query


class InstagramController(PlatformController):
    platform = "instagram"
    base_url = "https://www.instagram.com"

    def search_url(self, query: str, category: str = "all") -> str:
        return f"https://www.instagram.com/explore/search/keyword/?q={encoded_query(query)}"
