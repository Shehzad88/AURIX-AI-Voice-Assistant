"""Typed session context for conversational follow-up actions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse


@dataclass
class ConversationContext:
    active_application: str | None = None
    active_site: str | None = None
    active_search: dict[str, Any] | None = None
    selected_item: dict[str, Any] | None = None
    pending_operation: dict[str, Any] | None = None
    missing_parameters: list[str] = field(default_factory=list)
    recent_turns: list[dict[str, str]] = field(default_factory=list)

    def record_turn(self, role: str, text: str, *, limit: int = 12) -> None:
        self.recent_turns.append({"role": role, "text": str(text)[:1200]})
        del self.recent_turns[:-limit]

    def set_search(self, site: str, query: str, results: list[dict[str, Any]], source_url: str) -> None:
        self.active_site = site
        self.active_search = {
            "site": site,
            "query": query,
            "results": list(results),
            "source_url": source_url,
        }
        self.selected_item = None

    def results_for_page(self, current_url: str) -> list[dict[str, Any]]:
        """Return results only while the browser remains on their search or result page."""
        search = self.active_search
        if not search:
            return []
        current = urlparse(current_url)
        allowed = {search.get("source_url", "")}
        allowed.update(item.get("url", "") for item in search.get("results", []))
        if not current_url or current_url not in allowed:
            return []
        return list(search.get("results", []))

    def clear_search(self) -> None:
        self.active_search = None
        self.selected_item = None

    def begin_operation(self, operation: str, missing: list[str] | None = None, **details: Any) -> None:
        self.pending_operation = {"name": operation, **details}
        self.missing_parameters = list(missing or [])

    def complete_operation(self) -> None:
        self.pending_operation = None
        self.missing_parameters.clear()

