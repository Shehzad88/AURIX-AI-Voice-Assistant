"""Safe platform navigation and draft preparation using the persistent browser."""

from __future__ import annotations

from pathlib import Path

from .facebook_controller import FacebookController
from .instagram_controller import InstagramController
from .linkedin_controller import LinkedInController
from .twitter_controller import TwitterController
from .youtube_controller import YouTubeController
from .reddit_controller import RedditController
from .tiktok_controller import TikTokController
from browser_agent import BrowserActionUncertain


class SocialMediaController:
    """Platform-specific search URLs; publishing remains a separate confirmed action."""

    CONTROLLERS = {
        "linkedin": LinkedInController,
        "instagram": InstagramController,
        "facebook": FacebookController,
        "x": TwitterController,
        "youtube": YouTubeController,
        "reddit": RedditController,
        "tiktok": TikTokController,
    }

    def __init__(self, browser):
        self.browser = browser
        self.controllers = {
            name: controller(browser) for name, controller in self.CONTROLLERS.items()
        }
        self.drafts: dict[str, dict[str, str]] = {}
        self.message_drafts: dict[str, dict[str, str]] = {}

    def open(self, platform: str):
        key = platform.casefold().strip()
        if key == "twitter":
            key = "x"
        controller = self.controllers.get(key)
        if controller is None:
            raise ValueError("Choose LinkedIn, Instagram, Facebook, X, YouTube, Reddit, or TikTok.")
        return controller.open()

    def search(self, platform: str, query: str, category: str = "all"):
        key = platform.casefold().strip()
        if key == "twitter":
            key = "x"
        kind = category.casefold().strip()
        text = " ".join(str(query or "").split())
        if not text:
            raise ValueError("Tell me what to search for.")
        controller = self.controllers.get(key)
        if controller is None:
            raise ValueError("Choose LinkedIn, Instagram, Facebook, X, YouTube, Reddit, or TikTok.")
        allowed_categories = {
            "linkedin": {"all", "people", "companies", "jobs"},
            "facebook": {"all", "people", "pages", "posts"},
            "instagram": {"all"}, "x": {"all", "people", "posts"}, "youtube": {"all"},
            "reddit": {"all"}, "tiktok": {"all"},
        }
        if kind not in allowed_categories[key]:
            raise ValueError("That search category is not supported on " + key.title() + ".")
        return controller.search(text, kind)

    def save_post_draft(self, platform: str, text: str, image_path: str | None = None) -> dict[str, str]:
        key = platform.casefold().strip()
        if key == "twitter":
            key = "x"
        if key not in {"linkedin", "facebook", "x", "instagram"}:
            raise ValueError("Choose LinkedIn, Facebook, Instagram, or X for a post draft.")
        content = " ".join(str(text or "").split())
        limits = {"linkedin": 3000, "facebook": 5000, "x": 280, "instagram": 2200}
        if not content or len(content) > limits[key]:
            raise ValueError("The post draft must contain 1 to 5000 characters.")
        draft = {"platform": key, "text": content}
        if image_path:
            image = Path(image_path).expanduser().resolve(strict=True)
            if key != "instagram":
                raise ValueError("An attached image is currently supported only for Instagram posts.")
            if not image.is_file() or image.suffix.casefold() not in {".jpg", ".jpeg", ".png"}:
                raise ValueError("Choose an existing JPEG or PNG image for Instagram.")
            if image.stat().st_size > 25 * 1024 * 1024:
                raise ValueError("The selected Instagram image exceeds 25 MB.")
            draft["image_path"] = str(image)
        self.drafts[key] = draft
        return dict(draft)

    def get_post_draft(self, platform: str) -> dict[str, str] | None:
        key = "x" if platform.casefold().strip() == "twitter" else platform.casefold().strip()
        draft = self.drafts.get(key)
        return dict(draft) if draft else None

    def publish_post_draft(self, platform: str) -> dict:
        key = "x" if platform.casefold().strip() == "twitter" else platform.casefold().strip()
        draft = self.get_post_draft(key)
        if not draft:
            raise ValueError("There is no reviewed post draft for " + key.title() + ".")
        try:
            if draft.get("image_path"):
                result = self.browser.submit_social_text_post(
                    key, draft["text"], image_path=draft["image_path"]
                )
            else:
                result = self.browser.submit_social_text_post(key, draft["text"])
        except BrowserActionUncertain:
            # Avoid making a second unintentional submission after an uncertain
            # outcome; the user must inspect the feed and prepare a fresh draft.
            self.drafts.pop(key, None)
            raise
        if result.get("verified"):
            self.drafts.pop(key, None)
        return result

    def save_message_draft(self, platform: str, recipient: str, content: str) -> dict[str, str]:
        key = "x" if platform.casefold().strip() == "twitter" else platform.casefold().strip()
        name = " ".join(str(recipient or "").split())
        text = " ".join(str(content or "").split())
        if key not in {"linkedin", "facebook", "instagram", "x"}:
            raise ValueError("Choose LinkedIn, Facebook, Instagram, or X for a message draft.")
        if not name or not text or len(name) > 160 or len(text) > 5000:
            raise ValueError("A recipient and message text are required.")
        draft = {"platform": key, "recipient": name, "text": text}
        self.message_drafts[key] = draft
        return dict(draft)

    def get_message_draft(self, platform: str) -> dict[str, str] | None:
        key = "x" if platform.casefold().strip() == "twitter" else platform.casefold().strip()
        draft = self.message_drafts.get(key)
        return dict(draft) if draft else None

    def send_message_draft(self, platform: str) -> dict:
        key = "x" if platform.casefold().strip() == "twitter" else platform.casefold().strip()
        draft = self.get_message_draft(key)
        if not draft:
            raise ValueError("There is no reviewed message draft for " + key.title() + ".")
        try:
            result = self.browser.submit_social_message(key, draft["recipient"], draft["text"])
        except BrowserActionUncertain:
            self.message_drafts.pop(key, None)
            raise
        if result.get("verified"):
            self.message_drafts.pop(key, None)
        return result


