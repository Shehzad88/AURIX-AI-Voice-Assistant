import unittest
from types import SimpleNamespace
from unittest.mock import patch

from browser_agent import BrowserAgent, BrowserAgentError
from browser_manager import BrowserManager


class FakeLink:
    def __init__(self, href, text="", aria_label="", title=""):
        self.attributes = {
            "href": href,
            "aria-label": aria_label,
            "title": title,
        }
        self.text = text

    def get_attribute(self, name):
        return self.attributes.get(name)

    def inner_text(self, timeout=None):
        return self.text


class FakeLocator:
    def __init__(self, links):
        self.links = links

    @property
    def first(self):
        return self

    def wait_for(self, timeout=None):
        return None

    def all(self):
        return self.links


class FakePage:
    def __init__(self, links):
        self.links = links
        self.navigation = None

    def goto(self, url, **_kwargs):
        self.navigation = url

    def locator(self, _selector):
        return FakeLocator(self.links)


class BrowserAgentSearchTests(unittest.TestCase):
    def test_service_role_tabs_reuse_single_browser_context(self):
        class Page:
            def __init__(self):
                self.url = "about:blank"
                self.front_count = 0

            def is_closed(self): return False
            def bring_to_front(self): self.front_count += 1
            def goto(self, url, **_kwargs): self.url = url
            def wait_for_timeout(self, _ms): pass
            def title(self): return self.url

        class Context:
            def __init__(self): self.pages = [Page()]
            def new_page(self):
                page = Page(); self.pages.append(page); return page

        manager = BrowserManager()
        manager._context = Context()
        manager._page = manager._context.pages[0]
        manager.open_url("https://www.youtube.com")
        youtube = manager._page
        manager.open_url("https://www.linkedin.com")
        linkedin = manager._page
        manager.open_url("https://www.youtube.com")
        self.assertIs(manager._page, youtube)
        self.assertIsNot(youtube, linkedin)
        self.assertEqual(len(manager._context.pages), 2)

    def test_supported_hosts_map_to_stable_roles(self):
        cases = {
            "https://www.youtube.com/": "youtube",
            "https://www.google.com/search?q=test": "google",
            "https://www.linkedin.com/feed/": "linkedin",
            "https://x.com/home": "x",
        }
        for url, expected in cases.items():
            with self.subTest(url=url): self.assertEqual(BrowserManager.role_for_url(url), expected)

    def test_youtube_home_recommendations_become_follow_up_results(self):
        page = FakePage([
            FakeLink("/watch?v=home1234", title="Recommended Python video"),
            FakeLink("/watch?v=home1234", title="Recommended Python video"),
            FakeLink("/watch?v=home5678", aria_label="Another recommended video"),
        ])
        page.url = "https://www.youtube.com/"
        page.title = lambda: "YouTube Home"
        agent = BrowserAgent()
        with patch.object(agent, "_active_page", return_value=page):
            result = agent.capture_youtube_home_results()
        self.assertEqual([item["id"] for item in result["results"]], ["home1234", "home5678"])
        self.assertEqual(agent.search_context["kind"], "home")
        self.assertEqual(agent.search_context["source_url"], page.url)

    def test_spoken_youtube_title_selects_matching_home_recommendation(self):
        agent = BrowserAgent()
        results = [
            {"id": "home1234", "title": "Python Voice Assistant Tutorial", "url": "https://www.youtube.com/watch?v=home1234"},
            {"id": "home5678", "title": "Arijit Singh New Song", "url": "https://www.youtube.com/watch?v=home5678"},
        ]

        def remember_home():
            agent.search_context = {
                "site": "youtube", "query": "YouTube home page videos", "results": results,
                "source_url": "https://www.youtube.com/", "kind": "home",
            }
            agent.media_context = {"query": "YouTube home page videos", "results": results, "index": 0, "kind": "video"}

        with patch.object(agent, "capture_youtube_home_results", side_effect=remember_home), \
             patch.object(agent, "play_youtube_result", return_value={"title": "Arijit Singh New Song", "playing": True}) as play:
            result = agent.open_youtube_home_video("Arijit Singh", play=True)
        self.assertEqual(result["title"], "Arijit Singh New Song")
        play.assert_called_once_with(1)

    def test_reopen_closed_tab_restores_saved_url_in_a_new_page(self):
        original = SimpleNamespace(
            url="https://example.com/page", title=lambda: "Example",
            goto=lambda *_args, **_kwargs: None,
        )
        context = SimpleNamespace(new_page=lambda: original)
        agent = BrowserAgent()
        agent._context = context
        agent._page = SimpleNamespace(is_closed=lambda: False)
        agent.last_closed_tab = {"url": "https://example.com/page", "title": "Example"}
        with patch.object(agent, "_active_page", return_value=agent._page):
            result = agent.reopen_closed_tab()
        self.assertEqual(result, {"url": "https://example.com/page", "title": "Example"})
        self.assertIs(agent._page, original)
        self.assertIsNone(agent.last_closed_tab)

    def test_browser_shortcut_uses_supported_action_mapping(self):
        presses = []
        page = SimpleNamespace(
            keyboard=SimpleNamespace(press=presses.append),
            url="https://example.com", title=lambda: "Example",
        )
        agent = BrowserAgent()
        with patch.object(agent, "_active_page", return_value=page):
            result = agent.browser_shortcut("downloads")
        self.assertEqual(presses, ["Control+j"])
        self.assertEqual(result["action"], "downloads")

    def test_page_zoom_is_clamped_and_applied(self):
        calls = []
        page = SimpleNamespace(
            evaluate=lambda _script, direction: calls.append(direction) or 200,
            url="https://example.com",
        )
        agent = BrowserAgent()
        with patch.object(agent, "_active_page", return_value=page):
            result = agent.zoom("in")
        self.assertEqual(result["zoom_percent"], 200)
        self.assertEqual(calls, ["in"])

    def test_active_page_restarts_after_playwright_context_is_closed(self):
        agent = BrowserAgent()
        replacement_page = SimpleNamespace(is_closed=lambda: False, url="about:blank")

        class ClosedContext:
            @property
            def pages(self):
                raise RuntimeError("Target page, context or browser has been closed")

        agent._context = ClosedContext()

        def recover():
            agent._context = SimpleNamespace(pages=[replacement_page])
            agent._page = replacement_page

        with patch.object(agent, "_ensure_context"), patch.object(agent, "close", side_effect=recover):
            self.assertIs(agent._active_page(), replacement_page)

    def test_unrecoverable_browser_context_returns_clear_error(self):
        agent = BrowserAgent()

        class ClosedContext:
            @property
            def pages(self):
                raise RuntimeError("Target page, context or browser has been closed")

        agent._context = ClosedContext()
        with patch.object(agent, "_ensure_context"), patch.object(agent, "close"):
            with self.assertRaisesRegex(BrowserAgentError, "Reopen the browser"):
                agent._active_page()

    def test_new_tab_retries_after_browser_context_closes(self):
        agent = BrowserAgent()
        new_page = SimpleNamespace(url="about:blank", title=lambda: "New Tab")

        class ClosedContext:
            def new_page(self):
                raise RuntimeError("Target page, context or browser has been closed")

        class OpenContext:
            def new_page(self):
                return new_page

        agent._context = ClosedContext()
        with patch.object(agent, "_ensure_context"), patch.object(
            agent, "close", side_effect=lambda: setattr(agent, "_context", OpenContext()),
        ):
            self.assertEqual(agent.open_new_tab(), {"url": "about:blank", "title": "New Tab"})

    def test_youtube_results_dedupe_ids_and_choose_accessible_titles(self):
        page = FakePage([
            FakeLink("/watch?v=video123", text="3:43"),
            FakeLink(
                "/watch?v=video123",
                text="Arijit Singh - Example Song (Official Video) 3:43",
                aria_label="Arijit Singh - Example Song (Official Video) 3 minutes, 43 seconds",
            ),
            FakeLink("/watch?v=other123", text="Unrelated comedy clip 8:22"),
        ])
        agent = BrowserAgent()
        with patch.object(agent, "_active_page", return_value=page):
            results = agent._youtube_results("Arijit Singh songs")
        self.assertEqual(len([item for item in results if item["id"] == "video123"]), 1)
        self.assertEqual(results[0]["id"], "video123")
        self.assertIn("Arijit Singh", results[0]["title"])
        self.assertNotEqual(results[0]["title"], "3:43")
        self.assertNotIn("minutes", results[0]["title"])

    def test_latest_youtube_search_uses_upload_date_order(self):
        page = FakePage([
            FakeLink("/watch?v=newsong1", text="Arijit Singh - New Song"),
            FakeLink("/watch?v=oldsong1", text="Arijit Singh - Old Song"),
        ])
        agent = BrowserAgent()
        with patch.object(agent, "_active_page", return_value=page):
            results = agent._youtube_results("latest Arijit Singh song")
        self.assertIn("sp=CAI%3D", page.navigation)
        self.assertEqual([item["id"] for item in results], ["newsong1", "oldsong1"])

    def test_stale_search_results_are_rejected_after_navigation(self):
        agent = BrowserAgent()
        agent.search_context = {
            "site": "google", "query": "example", "source_url": "https://google.com/search?q=example",
            "results": [{"title": "Example", "url": "https://example.com"}],
        }
        with patch.object(BrowserAgent, "current_url", new_callable=lambda: property(lambda _self: "https://unrelated.example/")):
            with self.assertRaisesRegex(BrowserAgentError, "Search again"):
                agent._assert_search_context_current()

    def test_open_search_result_rejected_when_browser_moved_elsewhere(self):
        agent = BrowserAgent()
        agent.search_context = {
            "site": "google", "query": "example", "source_url": "https://google.com/search?q=example",
            "results": [{"title": "Example", "url": "https://example.com"}],
        }
        with patch.object(BrowserAgent, "current_url", new_callable=lambda: property(lambda _self: "https://unrelated.example/")):
            with self.assertRaisesRegex(BrowserAgentError, "no longer the active page"):
                agent.open_search_result(0)


if __name__ == "__main__":
    unittest.main()
