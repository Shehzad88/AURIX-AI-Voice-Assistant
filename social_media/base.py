"""Common safe browser adapter for social network pages."""

from __future__ import annotations

from urllib.parse import quote_plus


class PlatformController:
    platform = ""
    base_url = ""

    def __init__(self, browser):
        self.browser = browser

    def open(self):
        return self.browser.open_url(self.base_url)

    def search_url(self, query: str, category: str = "all") -> str:
        raise NotImplementedError

    def search(self, query: str, category: str = "all"):
        text = " ".join(str(query or "").split())
        if not text:
            raise ValueError("Tell me what to search for.")
        return self.browser.open_url(self.search_url(text, category))


def encoded_query(query: str) -> str:
    return quote_plus(query)
