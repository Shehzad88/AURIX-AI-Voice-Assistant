import unittest
from unittest.mock import patch

from core.conversation_manager import ConversationContext
from social_media.controller import SocialMediaController
from browser_agent import BrowserAgent, BrowserAgentError


class ConversationContextTests(unittest.TestCase):
    def test_result_ordinals_only_apply_to_search_or_result_pages(self):
        context = ConversationContext()
        results = [{"title": "Docs", "url": "https://docs.example/"}]
        context.set_search("google", "docs", results, "https://google.example/search?q=docs")
        self.assertEqual(context.results_for_page("https://google.example/search?q=docs"), results)
        self.assertEqual(context.results_for_page("https://docs.example/"), results)
        self.assertEqual(context.results_for_page("https://other.example/"), [])

    def test_turn_history_is_bounded(self):
        context = ConversationContext()
        for index in range(15):
            context.record_turn("user", str(index))
        self.assertEqual(len(context.recent_turns), 12)
        self.assertEqual(context.recent_turns[0]["text"], "3")


class SocialControllerTests(unittest.TestCase):
    def test_linkedin_jobs_use_jobs_search_route(self):
        class Browser:
            def open_url(self, url):
                return {"url": url, "title": "LinkedIn"}

        result = SocialMediaController(Browser()).search("linkedin", "frontend developer", "jobs")
        self.assertIn("/search/results/jobs/", result["url"])
        self.assertIn("frontend+developer", result["url"])

    def test_twitter_alias_uses_x_search(self):
        class Browser:
            def open_url(self, url):
                return {"url": url, "title": "X"}

        result = SocialMediaController(Browser()).search("twitter", "python", "posts")
        self.assertIn("x.com/search", result["url"])

    def test_platform_and_category_are_allowlisted(self):
        controller = SocialMediaController(object())
        with self.assertRaises(ValueError):
            controller.search("unknown", "query")
        with self.assertRaises(ValueError):
            controller.search("linkedin", "query", "private_messages")

    def test_message_draft_is_local_and_platform_scoped(self):
        controller = SocialMediaController(object())
        draft = controller.save_message_draft("twitter", "A User", "Hello there")
        self.assertEqual(draft, {"platform": "x", "recipient": "A User", "text": "Hello there"})
        self.assertIsNone(controller.get_message_draft("linkedin"))
        self.assertEqual(controller.get_message_draft("x"), draft)

    def test_posting_requires_supported_site_and_text(self):
        agent = BrowserAgent()
        with self.assertRaisesRegex(BrowserAgentError, "matching LinkedIn"):
            with patch.object(agent, "_active_page", return_value=type("Page", (), {"url": "https://example.com"})()):
                agent.submit_social_text_post("linkedin", "Reviewed post")

    def test_instagram_text_only_publish_is_not_supported(self):
        agent = BrowserAgent()
        with self.assertRaisesRegex(BrowserAgentError, "user-selected JPEG or PNG image"):
            agent.submit_social_text_post("instagram", "Text only")


if __name__ == "__main__":
    unittest.main()
