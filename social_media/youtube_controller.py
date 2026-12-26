from .base import PlatformController, encoded_query


class YouTubeController(PlatformController):
    platform = "youtube"
    base_url = "https://www.youtube.com"

    def search_url(self, query: str, category: str = "all") -> str:
        return f"https://www.youtube.com/results?search_query={encoded_query(query)}"
