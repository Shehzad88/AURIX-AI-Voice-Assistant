"""Single-session Chrome manager with one reusable tab per service role."""
from __future__ import annotations

import os
import socket
from urllib.parse import urlparse

from browser_agent import BrowserAgent, BrowserAgentError


class BrowserManager(BrowserAgent):
    """Manage the assistant's single persistent Playwright browser session."""

    ROLES = {"youtube", "google", "linkedin", "instagram", "facebook", "x", "reddit", "tiktok"}

    def __init__(self, *, playwright_factory=None, profile_dir: str | None = None):
        super().__init__(playwright_factory=playwright_factory, profile_dir=profile_dir)
        self._role_pages = {}
        self.cdp_url = None

    def _ensure_context(self):
        if self._context is not None:
            return self._context
        configured_cdp = os.environ.get("VOICE_BROWSER_CDP_URL", "").strip()
        if not configured_cdp:
            try:
                port = int(os.environ.get("VOICE_BROWSER_DEBUG_PORT", "9222"))
            except ValueError as error:
                raise BrowserAgentError("VOICE_BROWSER_DEBUG_PORT must be an integer from 1024 to 65535.") from error
            if not 1024 <= port <= 65535:
                raise BrowserAgentError("VOICE_BROWSER_DEBUG_PORT must be an integer from 1024 to 65535.")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.15):
                    # Reuse an already assistant-enabled Chrome instead of
                    # launching a second browser process.
                    self.cdp_url = f"http://127.0.0.1:{port}"
                    configured_cdp = self.cdp_url
            except (OSError, ValueError):
                pass
        super()._ensure_context()
        # A listening port or a successful launch is not enough to report the
        # browser ready. Exercise the selected page through Playwright first.
        try:
            page = self._page
            if page is None or page.is_closed():
                raise RuntimeError("No active page was created.")
            page.evaluate("() => document.readyState")
            if page not in self._context.pages:
                raise RuntimeError("The active page is not part of the connected browser context.")
        except Exception as error:
            self.close()
            raise BrowserAgentError(
                "Chrome responded, but Playwright could not verify an active controlled page. "
                "Check VOICE_BROWSER_CDP_URL and its debugging port, or try again after the controlled browser closes. "
                + str(error)
            ) from error
        return self._context

    @classmethod
    def role_for_url(cls, url: str) -> str | None:
        """Map supported service URLs to a stable browser-tab role."""
        host = (urlparse(url).hostname or "").casefold()
        if host.endswith("youtube.com") or host == "youtu.be": return "youtube"
        if host.endswith("google.com") or host.endswith("google.ca") or host.endswith("google.co.uk"): return "google"
        domains = {
            "linkedin.com": "linkedin", "instagram.com": "instagram", "facebook.com": "facebook",
            "x.com": "x", "twitter.com": "x", "reddit.com": "reddit", "tiktok.com": "tiktok",
        }
        return next((role for domain, role in domains.items() if host == domain or host.endswith("." + domain)), None)

    def open_url(self, url: str) -> dict[str, str]:
        """Focus the existing role tab or open that role in the same context."""
        target = self._validate_url(url)
        role = self.role_for_url(target)
        if role is None:
            return super().open_url(target)
        context = self._ensure_context()
        page = self._role_pages.get(role)
        if page is None:
            for open_page in context.pages:
                if not open_page.is_closed() and self.role_for_url(open_page.url) == role:
                    page = open_page
                    self._role_pages[role] = page
                    break
        if page is None or page.is_closed():
            # Reuse the initial blank/current page for the first role. Further
            # services get tabs in this same Chrome window/context.
            if self._page is not None and self._page.url in ("about:blank", ""):
                page = self._page
            else:
                page = context.new_page()
            self._role_pages[role] = page
        self._page = page
        try:
            page.bring_to_front()
        except Exception:
            pass
        try:
            return super().open_url(target)
        except Exception as error:
            if page.is_closed():
                self._role_pages.pop(role, None)
            if isinstance(error, BrowserAgentError):
                raise
            raise BrowserAgentError("Could not open the service tab: " + str(error)) from error

    def close(self) -> None:
        self._role_pages.clear()
        self.cdp_url = None
        super().close()

    def close_tab(self, index: int):
        pages = [page for page in self._context.pages if not page.is_closed()] if self._context else []
        closing = pages[index] if 0 <= index < len(pages) else None
        closing_role = self.role_for_url(closing.url) if closing is not None else None
        result = super().close_tab(index)
        if closing_role and self._role_pages.get(closing_role) is closing:
            self._role_pages.pop(closing_role, None)
        return result
