from .base import PlatformController, encoded_query


class FacebookController(PlatformController):
    platform = "facebook"
    base_url = "https://www.facebook.com"

    def search_url(self, query: str, category: str = "all") -> str:
        route = category if category in {"people", "pages", "posts"} else "top"
        return f"https://www.facebook.com/search/{route}/?q={encoded_query(query)}"
