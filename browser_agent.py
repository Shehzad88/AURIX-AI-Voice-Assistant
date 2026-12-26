"""Persistent, visible Playwright browser controls for user-directed browsing."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote_plus, urlparse

from rapidfuzz import fuzz, process
from security.permission_manager import PermissionManager


class BrowserAgentError(RuntimeError):
    pass


class BrowserConfirmationRequired(BrowserAgentError):
    pass


class BrowserActionUncertain(BrowserAgentError):
    """The site accepted a click but the resulting external state was not verifiable."""


class BrowserAgent:
    def __init__(self, *, playwright_factory=None, profile_dir: str | None = None):
        self._playwright_factory = playwright_factory
        self._playwright = None
        self._context = None
        self._page = None
        self._owns_context = True
        self.profile_dir = profile_dir
        self.media_context: dict[str, Any] | None = None
        self.search_context: dict[str, Any] | None = None
        self.last_closed_tab: dict[str, str] | None = None

    def has_active_page(self) -> bool:
        return self._context is not None and self._page is not None and not self._page.is_closed()

    @property
    def current_url(self) -> str:
        return self._page.url if self.has_active_page() else ""

    @property
    def active_tab_index(self) -> int:
        if not self.has_active_page():
            return 0
        pages = [page for page in self._context.pages if not page.is_closed()]
        return pages.index(self._page)

    @property
    def tab_count(self) -> int:
        if self._context is None:
            return 0
        return sum(not page.is_closed() for page in self._context.pages)

    def _ensure_context(self):
        if self._context is not None:
            return
        factory = self._playwright_factory
        if factory is None:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError as error:
                raise BrowserAgentError(
                    "Browser automation needs Playwright. Install requirements-optional.txt "
                    "and run python -m playwright install chromium."
                ) from error
            factory = sync_playwright

        try:
            self._playwright = factory().start()
            cdp_url = (getattr(self, "cdp_url", None) or os.environ.get("VOICE_BROWSER_CDP_URL", "")).strip()
            if cdp_url:
                self._context = self._playwright.chromium.connect_over_cdp(cdp_url).contexts[0]
                self._owns_context = False
                pages = self._context.pages
                self._page = pages[-1] if pages else self._context.new_page()
                return

            profile = self.profile_dir or os.environ.get("VOICE_BROWSER_PROFILE_DIR")
            if not profile:
                local_app_data = os.environ.get("LOCALAPPDATA")
                profile_root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
                profile = str(profile_root / "VoiceAssistant" / "BrowserProfile")
            Path(profile).mkdir(parents=True, exist_ok=True)
            launch_options: dict[str, Any] = {
                "user_data_dir": profile,
                "headless": os.environ.get("VOICE_BROWSER_HEADLESS", "0").casefold() in ("1", "true", "yes"),
                "viewport": {"width": 1280, "height": 900},
            }
            debug_port_text = os.environ.get("VOICE_BROWSER_DEBUG_PORT", "9222").strip()
            try:
                debug_port = int(debug_port_text)
            except ValueError as error:
                raise BrowserAgentError("VOICE_BROWSER_DEBUG_PORT must be an integer from 1024 to 65535.") from error
            if not 1024 <= debug_port <= 65535:
                raise BrowserAgentError("VOICE_BROWSER_DEBUG_PORT must be an integer from 1024 to 65535.")
            launch_options["args"] = [f"--remote-debugging-port={debug_port}"]
            channel = os.environ.get("VOICE_BROWSER_CHANNEL", "").strip()
            if not channel and os.name == "nt":
                chrome_paths = (
                    Path(os.environ.get("PROGRAMFILES", "C:\\Program Files")) /
                    "Google" / "Chrome" / "Application" / "chrome.exe",
                    Path(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")) /
                    "Google" / "Chrome" / "Application" / "chrome.exe",
                    Path(os.environ.get("LOCALAPPDATA", "")) /
                    "Google" / "Chrome" / "Application" / "chrome.exe",
                )
                if any(path.is_file() for path in chrome_paths):
                    channel = "chrome"
            if channel:
                launch_options["channel"] = channel
            self._context = self._playwright.chromium.launch_persistent_context(**launch_options)
            self._owns_context = True
            pages = self._context.pages
            self._page = pages[0] if pages else self._context.new_page()
        except Exception as error:
            self.close()
            raise BrowserAgentError("Could not start the persistent Playwright browser: " + str(error)) from error

    @staticmethod
    def _validate_url(url: str) -> str:
        value = str(url or "").strip()
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Use a complete http or https URL without embedded credentials.")
        return value

    def _active_page(self):
        last_error = None
        for attempt in range(2):
            try:
                self._ensure_context()
                if self._page is None or self._page.is_closed():
                    pages = self._context.pages
                    self._page = pages[-1] if pages else self._context.new_page()
                self._page.evaluate("() => document.readyState")
                if self._page not in self._context.pages:
                    raise RuntimeError("The active page is no longer part of the browser context.")
                return self._page
            except Exception as error:
                last_error = error
                if attempt == 0:
                    # A user may close Chrome, or Chromium may disconnect while
                    # a command is running. Discard the stale Playwright objects
                    # and make one clean launch/reconnect attempt.
                    self.close()
        raise BrowserAgentError(
            "The browser session is no longer available. Reopen the browser and try again. "
            + str(last_error)
        ) from last_error

    def open_url(self, url: str) -> dict[str, str]:
        target = self._validate_url(url)
        page = self._active_page()
        try:
            page.goto(target, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(300)
        except Exception as error:
            raise BrowserAgentError("Navigation did not complete: " + str(error)) from error
        parsed = urlparse(page.url)
        if parsed.hostname != urlparse(target).hostname:
            raise BrowserAgentError("The browser did not reach the requested website.")
        return {"url": page.url, "title": page.title()}

    def search_web(self, query: str, *, site: str = "google") -> dict[str, Any]:
        text = str(query or "").strip()
        if not text:
            raise ValueError("Tell me what to search for.")
        hosts = {
            "google": "https://www.google.com/search?q=",
            "youtube": "https://www.youtube.com/results?search_query=",
            "linkedin": "https://www.linkedin.com/search/results/all/?keywords=",
        }
        if site not in hosts:
            raise ValueError("Search is supported on Google, YouTube, or LinkedIn.")
        result = self.open_url(hosts[site] + quote_plus(text))
        page = self._active_page()
        try:
            page_text = page.locator("body").inner_text(timeout=2500).casefold()
        except Exception:
            page_text = ""
        if site == "google" and (
            "/sorry/" in urlparse(result["url"]).path or "unusual traffic" in page_text
        ):
            raise BrowserAgentError(
                "Google requires human verification for this search. Complete its check manually; "
                "the assistant will not bypass it."
            )
        if "just a moment" in result["title"].casefold() or "verify you are human" in page_text:
            raise BrowserAgentError(
                site.title() + " requires human verification. Complete it manually; "
                "the assistant will not bypass it."
            )
        results = self._extract_search_results(site, text)
        self.search_context = {
            "site": site, "query": text, "results": results,
            "source_url": result["url"],
        }
        return {"site": site, "query": text, **result, "results": results}

    def _extract_search_results(self, site: str, query: str) -> list[dict[str, str]]:
        page = self._active_page()
        if site == "youtube":
            return self._youtube_results(query)
        if site == "google":
            selectors = "div#search a:has(h3)"
        elif site == "linkedin":
            selectors = "main a[href]"
        else:
            return []

        results: list[dict[str, str]] = []
        seen: set[str] = set()
        try:
            if site == "google":
                page.locator(selectors).first.wait_for(timeout=8000)
            links = page.locator(selectors).all()
            for link in links:
                href = link.get_attribute("href") or ""
                title = " ".join((link.inner_text(timeout=1000) or "").split())
                parsed = urlparse(href)
                if (
                    not title
                    or parsed.scheme not in ("http", "https")
                    or not parsed.hostname
                    or parsed.hostname in ("google.com", "youtube.com")
                    or parsed.hostname.endswith((".google.com", ".youtube.com"))
                    or href in seen
                ):
                    continue
                seen.add(href)
                results.append({"title": title[:240], "url": href})
                if len(results) >= 12:
                    break
        except Exception as error:
            raise BrowserAgentError("Could not inspect search results: " + str(error)) from error
        return results

    def _assert_search_context_current(self) -> None:
        context = self.search_context
        if not context or not context.get("results"):
            raise BrowserAgentError("There are no inspected search results. Search first.")
        source_url = context.get("source_url")
        if source_url:
            allowed_urls = {source_url, *(item.get("url", "") for item in context["results"])}
            if self.current_url not in allowed_urls:
                raise BrowserAgentError("Those results are no longer the active page. Search again before choosing a result.")

    def open_search_result(self, index: int = 0, *, site: str | None = None) -> dict[str, str]:
        context = self.search_context
        if not context or not context.get("results"):
            raise BrowserAgentError("There are no inspected search results to open. Search first.")
        if site and context["site"] != site:
            raise BrowserAgentError("The most recent results are from " + context["site"] + ", not " + site + ".")
        results = context["results"]
        if not 0 <= int(index) < len(results):
            raise ValueError("That search result number is not available.")
        # Result references are scoped to the page where they were inspected.
        # Once the user navigates elsewhere, old ordinals must not silently act
        # on stale page context. Continue allowing a different result after one
        # result has already been opened.
        self._assert_search_context_current()
        result = results[int(index)]
        opened = self.open_url(result["url"])
        if context["site"] == "youtube" and self.media_context:
            self.media_context["index"] = int(index)
        return {**result, **opened, "index": int(index) + 1}

    def active_page_info(self) -> dict[str, Any]:
        page = self._active_page()
        return {
            "url": page.url,
            "title": page.title(),
            "tab_index": self.active_tab_index + 1,
            "tab_count": self.tab_count,
        }

    def list_tabs(self) -> list[dict[str, Any]]:
        self._ensure_context()
        pages = [page for page in self._context.pages if not page.is_closed()]
        return [
            {
                "index": index + 1,
                "active": page is self._page,
                "url": page.url,
                "title": page.title(),
            }
            for index, page in enumerate(pages)
        ]

    def refresh(self) -> dict[str, str]:
        page = self._active_page()
        try:
            page.reload(wait_until="domcontentloaded", timeout=25000)
        except Exception as error:
            raise BrowserAgentError("Could not refresh the current page: " + str(error)) from error
        return {"url": page.url, "title": page.title()}

    def screenshot(self, path: str) -> dict[str, str]:
        page = self._active_page()
        target = Path(path).expanduser().resolve()
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(target), full_page=False)
        except Exception as error:
            raise BrowserAgentError("Could not capture the browser page: " + str(error)) from error
        return {"path": str(target), "url": page.url, "title": page.title()}

    def download_public_pdf(self, description: str, *, downloads_dir: str | None = None) -> dict[str, Any]:
        query = " ".join(str(description or "").split())
        if not query:
            raise ValueError("Describe the PDF you want to download.")
        page = self._active_page()
        links = page.locator("a[href]").evaluate_all(
            """elements => elements.map((e, i) => ({
                index: i,
                name: (e.getAttribute('aria-label') || e.innerText ||
                       e.getAttribute('title') || '').trim(),
                href: e.href,
                visible: Boolean(e.getClientRects().length)
            })).filter(e => e.name && e.visible)"""
        )
        candidates = [
            item for item in links
            if urlparse(item["href"]).scheme in ("http", "https")
            and urlparse(item["href"]).path.casefold().endswith(".pdf")
        ]
        if not candidates:
            raise BrowserAgentError("I could not find a visible public PDF link on this page.")
        match = process.extractOne(
            query,
            [item["name"] + " " + item["href"] for item in candidates],
            scorer=fuzz.WRatio,
            score_cutoff=65,
        )
        if not match:
            raise BrowserAgentError("I could not match that description to a PDF link.")
        selected = candidates[match[2]]
        if urlparse(selected["href"]).hostname != urlparse(page.url).hostname:
            raise BrowserAgentError("For safety, I only download PDFs hosted by the current website.")
        target_dir = Path(downloads_dir or (Path.home() / "Downloads")).expanduser()
        target_dir.mkdir(parents=True, exist_ok=True)
        raw_name = Path(urlparse(selected["href"]).path).name or "download.pdf"
        safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", raw_name)
        if not safe_name.casefold().endswith(".pdf"):
            safe_name += ".pdf"
        target = target_dir / safe_name
        if target.exists():
            target = target_dir / (target.stem + "-" + str(time.time_ns()) + ".pdf")
        while target.exists():
            target = target_dir / (target.stem + "-new.pdf")
        try:
            with page.expect_download(timeout=20000) as download_info:
                page.locator("a[href]").nth(selected["index"]).click(timeout=5000)
            download = download_info.value
            download.save_as(str(target))
        except Exception as error:
            raise BrowserAgentError(
                "The PDF download did not complete. The site may require login or block downloads: " +
                str(error)
            ) from error
        size = target.stat().st_size
        with target.open("rb") as downloaded:
            is_pdf = downloaded.read(5) == b"%PDF-"
        if not is_pdf or size > 50 * 1024 * 1024:
            target.unlink(missing_ok=True)
            raise BrowserAgentError(
                "The downloaded file was not a PDF or exceeded the 50 MB safety limit."
            )
        return {
            "path": str(target),
            "size_bytes": size,
            "source": selected["href"],
            "title": selected["name"],
        }

    def _youtube_results(self, query: str) -> list[dict[str, str]]:
        page = self._active_page()
        search_url = "https://www.youtube.com/results?search_query=" + quote_plus(query)
        if re.search(r"\b(latest|newest|recent)\b", query, re.IGNORECASE):
            search_url += "&sp=CAI%3D"
        try:
            page.goto(
                search_url,
                wait_until="domcontentloaded", timeout=25000,
            )
            page.locator("a[href*='/watch?v=']").first.wait_for(timeout=12000)
        except Exception as error:
            raise BrowserAgentError("YouTube search results did not load: " + str(error)) from error

        titles_by_id: dict[str, tuple[int, str]] = {}
        for link in page.locator("a[href*='/watch?v=']").all():
            try:
                href = link.get_attribute("href") or ""
                video_id = parse_qs(urlparse(href).query).get("v", [""])[0]
                if not re.fullmatch(r"[A-Za-z0-9_-]{6,}", video_id):
                    continue
                candidates = (
                    link.get_attribute("title") or "",
                    link.get_attribute("aria-label") or "",
                    link.inner_text(timeout=1200) or "",
                )
                for raw_title in candidates:
                    title = " ".join(raw_title.split())
                    title = re.sub(
                        r"\s+(?:(?:\d{1,2}:)?\d{1,2}:\d{2}|"
                        r"\d+\s+minutes?,\s+\d+\s+seconds?)(?:\s+Now playing)?$",
                        "",
                        title,
                        flags=re.IGNORECASE,
                    ).strip()
                    if not title or re.fullmatch(r"Now playing", title, re.IGNORECASE):
                        continue
                    score = int(fuzz.WRatio(query.casefold(), title.casefold()))
                    score += min(len(title), 200) // 100
                    previous = titles_by_id.get(video_id)
                    if previous is None or score > previous[0]:
                        titles_by_id[video_id] = (score, title)
            except Exception:
                continue
        results = [
            {
                "id": video_id,
                "title": title,
                "url": "https://www.youtube.com/watch?v=" + video_id,
            }
            for video_id, (_score, title) in titles_by_id.items()
        ]
        if not results:
            raise BrowserAgentError("YouTube loaded, but no accessible video results were found.")
        ranked = sorted(
            results,
            key=lambda result: fuzz.WRatio(query.casefold(), result["title"].casefold()),
            reverse=True,
        )
        return results if re.search(r"\b(latest|newest|recent)\b", query, re.IGNORECASE) else ranked

    def _youtube_playlists(self, query: str) -> list[dict[str, str]]:
        page = self._active_page()
        try:
            page.goto(
                "https://www.youtube.com/results?search_query=" + quote_plus(query),
                wait_until="domcontentloaded", timeout=25000,
            )
            page.locator("a[href*='list=']").first.wait_for(timeout=12000)
        except Exception as error:
            raise BrowserAgentError("YouTube playlist results did not load: " + str(error)) from error

        titles_by_id: dict[str, list[str]] = {}
        for link in page.locator("a[href*='list=']").all():
            try:
                href = link.get_attribute("href") or ""
                playlist_id = parse_qs(urlparse(href).query).get("list", [""])[0]
                title = (link.get_attribute("title") or link.inner_text(timeout=1200)).strip()
                if (
                    not playlist_id or not title
                    or title.casefold() == "view full playlist"
                    or re.fullmatch(r"\d+\s+videos?", title, re.IGNORECASE)
                ):
                    continue
                titles_by_id.setdefault(playlist_id, []).append(" ".join(title.split()))
            except Exception:
                continue
        results = []
        for playlist_id, titles in titles_by_id.items():
            title = max(
                titles,
                key=lambda candidate: fuzz.WRatio(query.casefold(), candidate.casefold()),
            )
            results.append({
                "id": playlist_id,
                "title": title,
                "url": "https://www.youtube.com/playlist?list=" + playlist_id,
            })
        if not results:
            raise BrowserAgentError("YouTube loaded, but no accessible playlists were found.")
        return sorted(
            results,
            key=lambda result: fuzz.WRatio(query.casefold(), result["title"].casefold()),
            reverse=True,
        )

    def search_youtube_channels(self, query: str) -> dict[str, Any]:
        text = " ".join(str(query or "").split()).strip()
        if not text:
            raise ValueError("Tell me which YouTube channel to search for.")
        page = self._active_page()
        search_url = "https://www.youtube.com/results?search_query=" + quote_plus(text) + "&sp=EgIQAg%3D%3D"
        try:
            page.goto(search_url, wait_until="domcontentloaded", timeout=25000)
            page.locator("ytd-channel-renderer a[href]").first.wait_for(timeout=12000)
        except Exception as error:
            raise BrowserAgentError("YouTube channel results did not load: " + str(error)) from error
        results: list[dict[str, str]] = []
        seen: set[str] = set()
        for link in page.locator("ytd-channel-renderer a[href]").all():
            try:
                href = link.get_attribute("href") or ""
                title = " ".join((link.get_attribute("title") or link.inner_text(timeout=1000) or "").split())
                if not title or not href.startswith(("/channel/", "/@")):
                    continue
                url = "https://www.youtube.com" + href.split("?", 1)[0]
                if url not in seen:
                    seen.add(url)
                    results.append({"title": title[:240], "url": url})
                if len(results) >= 12:
                    break
            except Exception:
                continue
        if not results:
            raise BrowserAgentError("YouTube loaded, but no accessible channel results were found.")
        self.media_context = None
        self.search_context = {"site": "youtube", "query": text, "results": results, "source_url": page.url, "kind": "channels"}
        return {"query": text, "results": results, "url": page.url, "title": page.title(), "kind": "channels"}

    def search_youtube(self, query: str, *, play: bool = False) -> dict[str, Any]:
        text = str(query or "").strip()
        if not text:
            raise ValueError("Tell me which song or video to search for.")
        is_playlist_search = bool(re.search(r"\bplaylists?\b", text, re.IGNORECASE))
        results = self._youtube_playlists(text) if is_playlist_search else self._youtube_results(text)
        self.media_context = {
            "query": text,
            "results": results,
            "index": 0,
            "kind": "playlist" if is_playlist_search else "video",
        }
        self.search_context = {
            "site": "youtube", "query": text, "results": results,
            "source_url": self.current_url,
        }
        if play:
            return {"query": text, "results": results, **self.play_youtube_result(0)}
        return {"query": text, "results": results, "playing": False}

    def capture_youtube_home_results(self, *, limit: int = 10) -> dict[str, Any]:
        """Remember visible video cards on the YouTube home page for ordinal follow-ups."""
        page = self._active_page()
        parsed = urlparse(page.url)
        if parsed.hostname not in ("youtube.com", "www.youtube.com") or parsed.path not in ("", "/"):
            raise BrowserAgentError("Open the YouTube home page before choosing one of its recommended videos.")
        results: list[dict[str, str]] = []
        seen: set[str] = set()
        try:
            links = page.locator("a[href*='/watch?v=']").all()
            for link in links:
                href = link.get_attribute("href") or ""
                video_id = parse_qs(urlparse(href).query).get("v", [""])[0]
                if not re.fullmatch(r"[A-Za-z0-9_-]{6,}", video_id) or video_id in seen:
                    continue
                title = ""
                for attribute in ("title", "aria-label"):
                    title = " ".join((link.get_attribute(attribute) or "").split())
                    if title:
                        break
                if not title:
                    title = " ".join((link.inner_text(timeout=1000) or "").split())
                if not title:
                    try:
                        title = " ".join(link.evaluate("""element => {
                            const card = element.closest('ytd-rich-item-renderer, ytd-video-renderer') || element;
                            const heading = card.querySelector('#video-title');
                            return heading?.getAttribute('title') || heading?.textContent || '';
                        }""").split())
                    except Exception:
                        title = ""
                title = re.sub(r"\s+(?:(?:\d{1,2}:)?\d{1,2}:\d{2})$", "", title).strip()
                if not title:
                    continue
                seen.add(video_id)
                results.append({
                    "id": video_id,
                    "title": title[:240],
                    "url": "https://www.youtube.com/watch?v=" + video_id,
                })
                if len(results) >= max(1, min(int(limit), 20)):
                    break
        except Exception as error:
            raise BrowserAgentError("Could not read video recommendations from YouTube: " + str(error)) from error
        if not results:
            raise BrowserAgentError("I could not find any accessible video recommendations on the YouTube home page.")
        self.search_context = {
            "site": "youtube", "query": "YouTube home page videos", "results": results,
            "source_url": page.url, "kind": "home",
        }
        self.media_context = {"query": "YouTube home page videos", "results": results, "index": 0, "kind": "video"}
        return {"query": "YouTube home page videos", "results": results, "url": page.url, "title": page.title()}

    def open_youtube_home_video(self, query: str, *, play: bool = False) -> dict[str, Any]:
        """Open the spoken title that best matches a visible home-page recommendation."""
        text = " ".join(str(query or "").split()).strip()
        if not text:
            raise ValueError("Say the title of a recommended YouTube video.")
        self.capture_youtube_home_results()
        context = self.search_context or {}
        results = context.get("results", [])
        match = process.extractOne(
            text, [item["title"] for item in results], scorer=fuzz.WRatio, score_cutoff=62,
        )
        if not match:
            raise BrowserAgentError("I could not match that title to a visible YouTube home-page recommendation.")
        index = match[2]
        if play:
            return self.play_youtube_result(index)
        return self.open_search_result(index, site="youtube")

    def play_youtube_result(self, index: int = 0) -> dict[str, Any]:
        if not self.media_context or not self.media_context["results"]:
            raise BrowserAgentError("There is no selected YouTube result. Search for a song or video first.")
        self._assert_search_context_current()
        results = self.media_context["results"]
        index = max(0, min(int(index), len(results) - 1))
        result = results[index]
        self.open_url(result.get("url") or ("https://www.youtube.com/watch?v=" + result["id"]))
        self.media_context["index"] = index
        state = self._media_state()
        if state["error"]:
            raise BrowserAgentError("YouTube player reported a media error: " + state["error"])
        if state["paused"]:
            page = self._active_page()
            try:
                page.locator("video").click(timeout=3000)
                page.wait_for_timeout(1200)
            except Exception:
                pass
            state = self._media_state()
        if state["paused"]:
            try:
                self.media_action("resume")
            except BrowserAgentError:
                pass
            state = self._media_state()
        if state["paused"]:
            raise BrowserAgentError(
                "The video page opened, but playback did not start. YouTube may require a manual play click."
            )
        return {
            "title": result["title"],
            "url": result["url"],
            "playing": True,
            "current_time": state["current_time"],
        }

    def _media_state(self) -> dict[str, Any]:
        page = self._active_page()
        try:
            video = page.locator("video").first
            video.wait_for(timeout=10000)
            return video.evaluate(
                "(v) => ({paused: v.paused, current_time: v.currentTime, "
                "duration: Number.isFinite(v.duration) ? v.duration : null, "
                "playback_rate: v.playbackRate, ready_state: v.readyState, "
                "error: v.error ? String(v.error.message || v.error.code) : ''})"
            )
        except Exception as error:
            raise BrowserAgentError("No accessible HTML media player is ready: " + str(error)) from error

    def media_action(self, action: str, *, value: float | None = None) -> dict[str, Any]:
        page = self._active_page()
        host = (urlparse(page.url).hostname or "").casefold()
        if not (host == "youtube.com" or host.endswith(".youtube.com") or host == "youtu.be"):
            raise BrowserAgentError("Open a YouTube video in the controlled browser before using YouTube player controls.")
        video = page.locator("video").first
        try:
            if action != "skip_ad":
                state = self._media_state()
            if action == "skip_ad":
                buttons = page.locator("button, [role='button']")
                candidates = buttons.evaluate_all(
                    """elements => elements.map((e, index) => ({
                        index,
                        visible: Boolean(e.getClientRects().length) && getComputedStyle(e).visibility !== 'hidden',
                        disabled: Boolean(e.disabled) || e.getAttribute('aria-disabled') === 'true',
                        name: (e.getAttribute('aria-label') || e.getAttribute('title') || e.innerText || '').trim(),
                        skipClass: /ytp-skip-ad-button|ytp-ad-skip-button/.test(String(e.className || '')),
                        skipLabel: /\\bskip\\b.*\\b(?:ads?|advert|advertisement|advertisements)\\b/i.test(
                            (e.getAttribute('aria-label') || e.getAttribute('title') || e.innerText || '').trim()
                        )
                    })).filter(e => e.visible && !e.disabled &&
                        (e.skipClass || e.skipLabel))"""
                )
                if not candidates:
                    raise BrowserAgentError("The Skip Ad button is not available yet.")
                if len(candidates) != 1:
                    raise BrowserAgentError("I found more than one visible Skip ad button and did not click.")
                buttons.nth(candidates[0]["index"]).click(timeout=3000)
                try:
                    page.wait_for_function(
                        "() => { const player = document.querySelector('.html5-video-player'); "
                        "return player && !player.classList.contains('ad-showing'); }",
                        timeout=5000,
                    )
                except Exception as error:
                    raise BrowserAgentError("YouTube did not confirm that the ad was skipped.") from error
                state = {"ad_skip_button_clicked": True}
            elif action in ("pause", "resume"):
                state = video.evaluate(
                    """async (v, action) => {
                        try {
                            if (action === "pause") v.pause();
                            else await v.play();
                            return {paused: v.paused, current_time: v.currentTime};
                        } catch (e) {
                            return {paused: v.paused, error: String(e)};
                        }
                    }""",
                    action,
                )
                expected_paused = action == "pause"
                if state["paused"] != expected_paused:
                    raise BrowserAgentError(state.get("error", "The player did not change playback state."))
            elif action == "skip":
                seconds = float(value or 10)
                state = video.evaluate(
                    "(v, seconds) => { v.currentTime = Math.max(0, Math.min(v.duration || Infinity, v.currentTime + seconds)); "
                    "return {current_time: v.currentTime, duration: v.duration}; }",
                    seconds,
                )
            elif action == "speed":
                speed = float(value or 1)
                if not 0.25 <= speed <= 2:
                    raise ValueError("Playback speed must be from 0.25x to 2x.")
                state = video.evaluate(
                    "(v, speed) => { v.playbackRate = speed; return {playback_rate: v.playbackRate}; }",
                    speed,
                )
                if abs(state["playback_rate"] - speed) > 0.01:
                    raise BrowserAgentError("The player did not apply the requested playback speed.")
            elif action == "restart":
                state = video.evaluate("(v) => { v.currentTime = 0; return {current_time: v.currentTime}; }")
            elif action in ("volume_up", "volume_down"):
                delta = 10 if action == "volume_up" else -10
                state = page.evaluate(
                    """async ([delta]) => {
                        const video = document.querySelector('video');
                        let player = document.querySelector('#movie_player');
                        const ytdPlayer = document.querySelector('ytd-player');
                        if (ytdPlayer && typeof ytdPlayer.getPlayer === 'function') {
                            try { player = ytdPlayer.getPlayer() || player; } catch (_) {}
                        }
                        let before;
                        let volumePercent;
                        if (player && typeof player.getVolume === 'function' && typeof player.setVolume === 'function') {
                            before = player.getVolume();
                            const target = Math.max(0, Math.min(100, before + delta));
                            if (delta > 0 && typeof player.isMuted === 'function' && player.isMuted()
                                && typeof player.unMute === 'function') player.unMute();
                            player.setVolume(target);
                            await new Promise(resolve => setTimeout(resolve, 100));
                            volumePercent = player.getVolume();
                        } else {
                            before = Math.round(video.volume * 100);
                            const target = Math.max(0, Math.min(100, before + delta));
                            video.volume = target / 100;
                            if (delta > 0) video.muted = false;
                            volumePercent = Math.round(video.volume * 100);
                        }
                        if (Math.abs(volumePercent - before) < 0.001 && video) {
                            before = Math.round(video.volume * 100);
                            const target = Math.max(0, Math.min(100, before + delta));
                            video.volume = target / 100;
                            if (delta > 0) video.muted = false;
                            volumePercent = Math.round(video.volume * 100);
                        }
                        const muted = player && typeof player.isMuted === 'function'
                            ? Boolean(player.isMuted())
                            : Boolean(video.muted);
                        return {before, volume: volumePercent / 100,
                            volume_percent: volumePercent, muted,
                            changed: Math.abs(volumePercent - before) > 0.001};
                    }""",
                    [delta],
                )
                if abs(state["volume_percent"] - max(0, min(100, state["before"] + delta))) > 1:
                    raise BrowserAgentError("The YouTube player did not apply the requested volume change.")
            elif action in ("volume_mute", "volume_unmute"):
                desired = action == "volume_mute"
                state = page.evaluate(
                    """async ([desired]) => {
                        const video = document.querySelector('video');
                        let player = document.querySelector('#movie_player');
                        const ytdPlayer = document.querySelector('ytd-player');
                        if (ytdPlayer && typeof ytdPlayer.getPlayer === 'function') {
                            try { player = ytdPlayer.getPlayer() || player; } catch (_) {}
                        }
                        if (player && typeof player.isMuted === 'function') {
                            if (desired && typeof player.mute === 'function') player.mute();
                            if (!desired && typeof player.unMute === 'function') player.unMute();
                        } else {
                            video.muted = desired;
                        }
                        if (video) video.muted = desired;
                        await new Promise(resolve => setTimeout(resolve, 100));
                        const muted = player && typeof player.isMuted === 'function'
                            ? Boolean(player.isMuted())
                            : Boolean(video.muted);
                        let volumePercent;
                        if (player && typeof player.getVolume === 'function') volumePercent = player.getVolume();
                        else volumePercent = Math.round(video.volume * 100);
                        return {muted, volume_percent: volumePercent};
                    }""",
                    [desired],
                )
                if state["muted"] != desired:
                    raise BrowserAgentError("The player did not apply the mute change.")
            elif action == "volume_set":
                target = int(value if value is not None else 0)
                if not 0 <= target <= 100:
                    raise ValueError("YouTube volume must be from 0 to 100 percent.")
                state = page.evaluate(
                    """async ([target]) => {
                        const video = document.querySelector('video');
                        let player = document.querySelector('#movie_player');
                        const ytdPlayer = document.querySelector('ytd-player');
                        if (ytdPlayer && typeof ytdPlayer.getPlayer === 'function') {
                            try { player = ytdPlayer.getPlayer() || player; } catch (_) {}
                        }
                        let before;
                        if (player && typeof player.getVolume === 'function') before = player.getVolume();
                        else before = Math.round(video.volume * 100);
                        if (player && typeof player.setVolume === 'function') {
                            player.setVolume(target);
                        } else {
                            video.volume = target / 100;
                        }
                        await new Promise(resolve => setTimeout(resolve, 100));
                        let volumePercent;
                        if (player && typeof player.getVolume === 'function') volumePercent = player.getVolume();
                        else volumePercent = Math.round(video.volume * 100);
                        if (Math.abs(volumePercent - target) > 1 && video) {
                            video.volume = target / 100;
                            volumePercent = Math.round(video.volume * 100);
                        }
                        return {before, volume_percent: volumePercent,
                            changed: Math.abs(volumePercent - before) > 0.001};
                    }""",
                    [target],
                )
                if abs(state["volume_percent"] - target) > 1:
                    raise BrowserAgentError("The YouTube player did not apply the requested volume.")
            elif action == "fullscreen":
                fullscreen_button = page.locator(".ytp-fullscreen-button").first
                try:
                    fullscreen_button.wait_for(timeout=3000)
                    fullscreen_button.click(timeout=3000)
                except Exception:
                    video.press("f")
                page.wait_for_timeout(500)
                state = {"fullscreen": page.evaluate(
                    "() => Boolean(document.fullscreenElement) || "
                    "document.querySelector('.ytp-fullscreen-button')?.getAttribute('title')?.toLowerCase().includes('exit')"
                )}
                if not state["fullscreen"]:
                    raise BrowserAgentError("The player did not enter fullscreen.")
            elif action == "exit_fullscreen":
                if page.evaluate("() => Boolean(document.fullscreenElement)"):
                    page.keyboard.press("Escape")
                else:
                    fullscreen_button = page.locator(".ytp-fullscreen-button").first
                    try:
                        fullscreen_button.wait_for(timeout=3000)
                        fullscreen_button.click(timeout=3000)
                    except Exception:
                        page.keyboard.press("Escape")
                page.wait_for_timeout(500)
                state = {"fullscreen": page.evaluate("() => Boolean(document.fullscreenElement)")}
                if state["fullscreen"]:
                    raise BrowserAgentError("The player did not exit fullscreen.")
            elif action in ("captions_on", "captions_off"):
                captions = page.locator(".ytp-subtitles-button").first
                captions.wait_for(timeout=5000)
                enabled = captions.get_attribute("aria-pressed") == "true"
                desired = action == "captions_on"
                if enabled != desired:
                    captions.click(timeout=3000)
                    page.wait_for_timeout(400)
                enabled = captions.get_attribute("aria-pressed") == "true"
                if enabled != desired:
                    raise BrowserAgentError("The YouTube player did not confirm the captions change.")
                state = {"captions_enabled": enabled}
            elif action in ("next", "previous"):
                if not self.media_context:
                    raise BrowserAgentError("There is no remembered YouTube search to continue.")
                next_index = self.media_context["index"] + (1 if action == "next" else -1)
                if not 0 <= next_index < len(self.media_context["results"]):
                    raise BrowserAgentError("There are no more remembered results in that direction.")
                return self.play_youtube_result(next_index)
            elif action == "info":
                state = {
                    **self._media_state(),
                    "title": page.title(),
                    "url": page.url,
                }
            else:
                raise ValueError("Unsupported media action.")
        except BrowserAgentError:
            raise
        except Exception as error:
            raise BrowserAgentError("The media action could not be completed: " + str(error)) from error
        return {"action": action, **state}

    def inspect_current_page(self, *, max_chars: int = 6000) -> dict[str, Any]:
        page = self._active_page()
        try:
            body = page.locator("body").inner_text(timeout=5000)
            controls = page.locator("button, a, input, textarea, select").evaluate_all(
                """elements => elements.slice(0, 100).map(e => ({
                    tag: e.tagName.toLowerCase(),
                    role: e.getAttribute('role') || '',
                    name: e.getAttribute('aria-label') || e.getAttribute('placeholder') ||
                          e.innerText || e.value || e.getAttribute('title') || '',
                    disabled: Boolean(e.disabled),
                    visible: Boolean(e.getClientRects().length),
                    type: e.getAttribute('type') || ''
                })).filter(e => e.name.trim() && e.visible)"""
            )
            aria = page.locator("body").aria_snapshot()[:max_chars]
        except Exception as error:
            raise BrowserAgentError("Could not inspect the current page: " + str(error)) from error
        return {
            "url": page.url,
            "title": page.title(),
            "text": body[:max_chars],
            "accessibility": aria,
            "controls": controls,
        }

    def click_element(self, description: str, *, confirmed: bool = False) -> dict[str, str]:
        query = " ".join(str(description or "").split())
        if not query:
            raise ValueError("Describe the link or button.")
        page = self._active_page()
        candidates = page.locator("button, a, [role='button'], [role='link']").evaluate_all(
            """elements => elements.map((e, i) => ({
                index: i,
                name: (e.getAttribute('aria-label') || e.innerText || e.getAttribute('title') || '').trim(),
                tag: e.tagName.toLowerCase(),
                role: e.getAttribute('role') || (e.tagName === 'BUTTON' ? 'button' : e.tagName === 'A' ? 'link' : ''),
                disabled: Boolean(e.disabled),
                visible: Boolean(e.getClientRects().length),
                post_form: Boolean(e.closest('form') && e.closest('form').method.toLowerCase() === 'post')
            })).filter(e => e.name && !e.disabled && e.visible)"""
        )
        names = [item["name"] for item in candidates]
        match = process.extractOne(query, names, scorer=fuzz.WRatio, score_cutoff=78)
        if not match:
            raise BrowserAgentError("I could not find a matching visible link or button.")
        best_name, score, _index = match
        same_score = [name for name in names if fuzz.WRatio(query, name) >= max(78, score - 4)]
        if len(same_score) != 1:
            raise BrowserAgentError("More than one page control matches. Please describe it more specifically.")
        matched = next(item for item in candidates if item["name"] == best_name)
        if matched["role"] not in ("button", "link"):
            raise BrowserAgentError("The matched control is not a supported link or button.")
        if not confirmed and PermissionManager.requires_confirmation(
            "click", best_name, post_form=matched["post_form"],
        ):
            raise BrowserConfirmationRequired(
                "This control may send, publish, delete, purchase, or change account state."
            )
        target = page.get_by_role(
            matched["role"],
            name=best_name,
            exact=True,
        ).first
        before_url = page.url
        try:
            target.click(timeout=5000)
            page.wait_for_timeout(500)
        except Exception as error:
            raise BrowserAgentError("The matching page control could not be clicked: " + str(error)) from error
        return {"name": best_name, "url": page.url, "navigated": page.url != before_url}

    def fill_element(self, description: str, text: str) -> dict[str, str]:
        label = " ".join(str(description or "").split())
        value = str(text or "")
        if not label or not value.strip():
            raise ValueError("Describe the field and provide the text to enter.")
        page = self._active_page()
        selectors = (
            "input:not([type='password']):not([type='hidden']), "
            "textarea, [contenteditable='true'], [role='textbox']"
        )
        controls = page.locator(selectors).evaluate_all(
            """elements => elements.map((e, i) => ({
                index: i,
                name: (e.getAttribute('aria-label') || e.getAttribute('placeholder') ||
                       e.getAttribute('name') || e.labels?.[0]?.innerText ||
                       e.getAttribute('title') || '').trim(),
                visible: Boolean(e.getClientRects().length),
                disabled: Boolean(e.disabled),
                readonly: Boolean(e.readOnly)
            })).filter(e => e.name && e.visible && !e.disabled && !e.readonly)"""
        )
        names = [item["name"] for item in controls]
        match = process.extractOne(label, names, scorer=fuzz.WRatio, score_cutoff=70)
        if not match:
            raise BrowserAgentError("I could not identify a matching visible text field.")
        matches = [item for item in controls if item["name"] == match[0]]
        if len(matches) != 1:
            raise BrowserAgentError("More than one field matches. Describe it more specifically.")
        locator = page.locator(selectors).nth(matches[0]["index"])
        try:
            locator.fill(value, timeout=5000)
            actual_value = locator.evaluate(
                "(e) => ('value' in e ? e.value : (e.innerText || e.textContent || '')).trim()"
            )
        except Exception as error:
            raise BrowserAgentError("Could not enter text in the selected field: " + str(error)) from error
        if actual_value != value:
            raise BrowserAgentError("The page did not retain the entered text.")
        return {"field": match[0], "characters": len(value), "submitted": False, "url": page.url}

    def submit_social_text_post(self, platform: str, text: str, *, image_path: str | None = None) -> dict[str, Any]:
        """Submit a reviewed post on supported platforms and verify its appearance."""
        key = "x" if platform.casefold().strip() == "twitter" else platform.casefold().strip()
        if key == "instagram":
            if not image_path:
                raise BrowserAgentError("Instagram posts need a user-selected JPEG or PNG image.")
            return self._submit_instagram_post(text, image_path)
        strategies = {
            "linkedin": {
                "hosts": {"linkedin.com", "www.linkedin.com"},
                "openers": ("Start a post", "Create a post"),
                "submit": re.compile(r"^(post|share)$", re.I),
                "verify": "div.feed-shared-update-v2, [data-urn*='activity']",
            },
            "facebook": {
                "hosts": {"facebook.com", "www.facebook.com"},
                "openers": ("What's on your mind", "Create post"),
                "submit": re.compile(r"^(post|share)$", re.I),
                "verify": "[role='article']",
            },
            "x": {
                "hosts": {"x.com", "www.x.com", "twitter.com", "www.twitter.com"},
                "openers": ("Post", "Compose post"),
                "submit": re.compile(r"^(post|tweet)$", re.I),
                "verify": "article",
            },
        }
        strategy = strategies.get(key)
        if strategy is None:
            raise BrowserAgentError("Text post submission is supported for LinkedIn, Facebook, and X. Instagram publishing requires a user-selected image.")
        value = str(text or "").strip()
        if not value or len(value) > 5000:
            raise ValueError("The post must contain 1 to 5000 characters.")
        page = self._active_page()
        host = (urlparse(page.url).hostname or "").casefold()
        if host not in strategy["hosts"]:
            label = {"linkedin": "LinkedIn", "facebook": "Facebook", "x": "X"}[key]
            raise BrowserAgentError("Open the matching " + label + " page in the controlled browser before publishing.")

        opener_error = None
        for opener in strategy["openers"]:
            try:
                self.click_element(opener, confirmed=True)
                opener_error = None
                break
            except BrowserAgentError as error:
                opener_error = error
        if opener_error:
            raise BrowserAgentError("I could not open the post composer: " + str(opener_error))

        page.wait_for_timeout(350)
        dialogs = page.locator("[role='dialog']")
        scope = dialogs.last if dialogs.count() else page
        fields_selector = "[role='textbox'], [contenteditable='true'], textarea"
        fields = scope.locator(fields_selector)
        field_meta = fields.evaluate_all(
            "elements => elements.map((e, i) => ({i, visible: !!e.getClientRects().length, "
            "name: (e.getAttribute('aria-label') || e.getAttribute('data-placeholder') || "
            "e.getAttribute('placeholder') || '').trim()})).filter(e => e.visible)"
        )
        named = [item for item in field_meta if item["name"]]
        if len(named) != 1:
            raise BrowserAgentError("I could not identify one unique post composer. Inspect the page and try again.")
        field = fields.nth(named[0]["i"])
        try:
            field.fill(value, timeout=5000)
            entered = field.evaluate("e => ('value' in e ? e.value : (e.innerText || e.textContent || '')).trim()")
        except Exception as error:
            raise BrowserAgentError("The post text could not be entered: " + str(error)) from error
        if entered != value:
            raise BrowserAgentError("The composer did not retain the reviewed text; nothing was submitted.")

        submit_buttons = scope.locator("button, [role='button']")
        button_meta = submit_buttons.evaluate_all(
            "elements => elements.map((e, i) => ({i, name: (e.getAttribute('aria-label') || "
            "e.innerText || e.getAttribute('title') || '').trim(), visible: !!e.getClientRects().length, "
            "disabled: !!e.disabled})).filter(e => e.visible && !e.disabled)"
        )
        matches = [item for item in button_meta if strategy["submit"].fullmatch(item["name"].strip())]
        if len(matches) != 1:
            raise BrowserAgentError("The post is ready for review, but I could not identify one unique publish button. Nothing was submitted.")
        try:
            submit_buttons.nth(matches[0]["i"]).click(timeout=5000)
            page.wait_for_timeout(1200)
        except Exception as error:
            raise BrowserAgentError("The reviewed post could not be submitted: " + str(error)) from error

        try:
            published = page.locator(strategy["verify"]).all_inner_texts()
        except Exception:
            published = []
        if not any(value in item for item in published):
            raise BrowserActionUncertain("The publish control was activated, but I could not verify the post in the feed. Check the page before trying again.")
        return {"platform": key, "text": value, "verified": True, "url": page.url}

    def _submit_instagram_post(self, text: str, image_path: str) -> dict[str, Any]:
        value = str(text or "").strip()
        image = Path(image_path).expanduser().resolve(strict=True)
        if not value or len(value) > 2200:
            raise ValueError("Instagram captions must contain 1 to 2200 characters.")
        if not image.is_file() or image.suffix.casefold() not in {".jpg", ".jpeg", ".png"}:
            raise ValueError("Choose an existing JPEG or PNG image for Instagram.")
        if image.stat().st_size > 25 * 1024 * 1024:
            raise ValueError("The selected image exceeds 25 MB.")
        page = self._active_page()
        host = (urlparse(page.url).hostname or "").casefold()
        if host not in {"instagram.com", "www.instagram.com"}:
            raise BrowserAgentError("Open Instagram in the controlled browser before publishing.")
        try:
            self.click_element("Create", confirmed=True)
            self.click_element("Post", confirmed=True)
            page.locator("input[type='file']").first.set_input_files(str(image), timeout=8000)
            page.wait_for_timeout(600)
            for _ in range(2):
                try:
                    self.click_element("Next", confirmed=True)
                    page.wait_for_timeout(350)
                except BrowserAgentError:
                    break
            dialogs = page.locator("[role='dialog']")
            scope = dialogs.last if dialogs.count() else page
            fields_selector = "[role='textbox'], [contenteditable='true'], textarea"
            fields = scope.locator(fields_selector)
            metadata = fields.evaluate_all(
                "elements => elements.map((e,i)=>({i,n:(e.getAttribute('aria-label')||e.getAttribute('placeholder')||e.getAttribute('data-placeholder')||'').trim(),v:!!e.getClientRects().length})).filter(e=>e.v&&e.n)"
            )
            if len(metadata) != 1:
                raise BrowserAgentError("I could not identify one Instagram caption field. Nothing was shared.")
            field = fields.nth(metadata[0]["i"])
            field.fill(value, timeout=5000)
            actual = field.evaluate("e => ('value' in e ? e.value : (e.innerText || e.textContent || '')).trim()")
            if actual != value:
                raise BrowserAgentError("Instagram did not retain the reviewed caption. Nothing was shared.")
            self.click_element("Share", confirmed=True)
            page.wait_for_timeout(1800)
        except BrowserAgentError:
            raise
        except Exception as error:
            raise BrowserAgentError("Instagram's post flow could not be completed: " + str(error)) from error
        try:
            posts = page.locator("article").all_inner_texts()
        except Exception:
            posts = []
        if not any(value in item for item in posts):
            raise BrowserActionUncertain("Instagram's Share control was activated, but I could not verify the caption in the feed. Check Instagram before trying again.")
        return {"platform": "instagram", "text": value, "image": str(image), "verified": True, "url": page.url}

    def submit_social_message(self, platform: str, recipient: str, text: str) -> dict[str, Any]:
        """Send a reviewed message only from a page that visibly matches its recipient."""
        key = "x" if platform.casefold().strip() == "twitter" else platform.casefold().strip()
        hosts = {
            "linkedin": {"linkedin.com", "www.linkedin.com"},
            "facebook": {"facebook.com", "www.facebook.com", "messenger.com", "www.messenger.com"},
            "instagram": {"instagram.com", "www.instagram.com"},
            "x": {"x.com", "www.x.com", "twitter.com", "www.twitter.com"},
        }
        if key not in hosts:
            raise BrowserAgentError("Choose LinkedIn, Facebook, Instagram, or X for messaging.")
        person = " ".join(str(recipient or "").split())
        value = str(text or "").strip()
        if not person or not value or len(value) > 5000:
            raise ValueError("A recipient and reviewed message text are required.")
        page = self._active_page()
        host = (urlparse(page.url).hostname or "").casefold()
        if host not in hosts[key]:
            raise BrowserAgentError("Open the " + key.title() + " conversation with " + person + " in the controlled browser first.")
        visible_name = " ".join([page.title(), *page.locator("h1, header").all_inner_texts()])
        if person.casefold() not in visible_name.casefold():
            raise BrowserAgentError("The active page does not visibly identify " + person + ". Open their conversation first.")
        try:
            self.click_element("Message", confirmed=True)
        except BrowserAgentError:
            # The current page may already be the open conversation.
            pass
        page.wait_for_timeout(300)
        dialogs = page.locator("[role='dialog']")
        scope = dialogs.last if dialogs.count() else page
        selector = "[role='textbox'], [contenteditable='true'], textarea"
        fields = scope.locator(selector)
        metadata = fields.evaluate_all(
            "elements => elements.map((e,i)=>({i,n:(e.getAttribute('aria-label')||e.getAttribute('placeholder')||e.getAttribute('data-placeholder')||'').trim(),v:!!e.getClientRects().length})).filter(e=>e.v&&e.n)"
        )
        if len(metadata) != 1:
            raise BrowserAgentError("I could not identify one unique message composer. Nothing was sent.")
        field = fields.nth(metadata[0]["i"])
        try:
            field.fill(value, timeout=5000)
            entered = field.evaluate("e => ('value' in e ? e.value : (e.innerText || e.textContent || '')).trim()")
        except Exception as error:
            raise BrowserAgentError("The message text could not be entered: " + str(error)) from error
        if entered != value:
            raise BrowserAgentError("The composer did not retain the reviewed message. Nothing was sent.")
        buttons = scope.locator("button, [role='button']")
        button_meta = buttons.evaluate_all(
            "elements=>elements.map((e,i)=>({i,n:(e.getAttribute('aria-label')||e.innerText||e.getAttribute('title')||'').trim(),v:!!e.getClientRects().length,d:!!e.disabled})).filter(e=>e.v&&!e.d)"
        )
        matches = [item for item in button_meta if re.fullmatch(r"send(?: message)?", item["n"].strip(), re.I)]
        if len(matches) != 1:
            raise BrowserAgentError("I could not identify one unique Send button. The message remains in the composer and was not sent.")
        try:
            buttons.nth(matches[0]["i"]).click(timeout=5000)
            page.wait_for_timeout(1200)
        except Exception as error:
            raise BrowserAgentError("The reviewed message could not be sent: " + str(error)) from error
        try:
            body_text = page.locator("body").inner_text(timeout=2500)
            remaining = fields.nth(metadata[0]["i"]).evaluate("e => ('value' in e ? e.value : (e.innerText || e.textContent || '')).trim()")
        except Exception:
            body_text, remaining = "", value
        if value not in body_text or remaining:
            raise BrowserActionUncertain("The Send control was activated, but I could not verify the message in the conversation. Check before trying again.")
        return {"platform": key, "recipient": person, "text": value, "verified": True, "url": page.url}

    def fill_search(self, text: str, description: str = "search") -> dict[str, str]:
        value = str(text or "").strip()
        if not value:
            raise ValueError("Tell me what text to enter.")
        page = self._active_page()
        controls = page.locator("input:not([type='password']), textarea, [role='searchbox']").evaluate_all(
            """elements => elements.map((e, i) => ({
                index: i,
                name: (e.getAttribute('aria-label') || e.getAttribute('placeholder') ||
                       e.getAttribute('name') || '').trim(),
                type: e.getAttribute('type') || ''
            }))"""
        )
        names = [item["name"] for item in controls]
        match = process.extractOne(description, names, scorer=fuzz.WRatio, score_cutoff=60)
        if not match:
            raise BrowserAgentError("I could not identify a search box on this page.")
        name = match[0]
        matches = [item for item in controls if item["name"] == name]
        if len(matches) != 1:
            raise BrowserAgentError("There is more than one matching input; please be more specific.")
        locator = page.locator("input:not([type='password']), textarea, [role='searchbox']").nth(matches[0]["index"])
        try:
            locator.fill(value, timeout=5000)
            locator.press("Enter", timeout=3000)
            page.wait_for_load_state("domcontentloaded", timeout=12000)
        except Exception as error:
            raise BrowserAgentError("The search could not be submitted: " + str(error)) from error
        return {"url": page.url, "query": value}

    def scroll(self, direction: str) -> dict[str, str]:
        if direction not in ("up", "down"):
            raise ValueError("Scroll direction must be up or down.")
        page = self._active_page()
        page.mouse.wheel(0, 700 if direction == "down" else -700)
        page.wait_for_timeout(250)
        return {"direction": direction, "url": page.url}

    def open_new_tab(self) -> dict[str, str]:
        last_error = None
        for attempt in range(2):
            try:
                self._ensure_context()
                self._page = self._context.new_page()
                return {"url": self._page.url, "title": self._page.title()}
            except Exception as error:
                last_error = error
                if attempt == 0:
                    self.close()
        raise BrowserAgentError(
            "I could not create a browser tab because the browser session closed. "
            "Reopen the browser and try again. " + str(last_error)
        ) from last_error

    def navigate_history(self, direction: str) -> dict[str, str]:
        if direction not in ("back", "forward"):
            raise ValueError("Navigation direction must be back or forward.")
        page = self._active_page()
        try:
            response = page.go_back(timeout=12000) if direction == "back" else page.go_forward(timeout=12000)
        except Exception as error:
            raise BrowserAgentError("Could not navigate " + direction + ": " + str(error)) from error
        if response is None:
            raise BrowserAgentError("There is no " + direction + " page in this tab's history.")
        return {"url": page.url, "title": page.title()}

    def switch_tab(self, index: int) -> dict[str, str]:
        self._ensure_context()
        pages = [page for page in self._context.pages if not page.is_closed()]
        if not 0 <= index < len(pages):
            raise ValueError("That browser tab number is not open.")
        self._page = pages[index]
        try:
            self._page.bring_to_front()
        except Exception as error:
            raise BrowserAgentError("The browser tab could not be activated: " + str(error)) from error
        return {"index": index, "url": self._page.url, "title": self._page.title()}

    def close_tab(self, index: int) -> dict[str, Any]:
        self._ensure_context()
        pages = [page for page in self._context.pages if not page.is_closed()]
        if not 0 <= index < len(pages):
            raise ValueError("That browser tab number is not open.")
        if len(pages) == 1:
            raise BrowserAgentError("I will not close the only browser tab.")
        closing = pages[index]
        self.last_closed_tab = {"url": closing.url, "title": closing.title()}
        closing.close()
        remaining = [page for page in self._context.pages if not page.is_closed()]
        self._page = remaining[min(index, len(remaining) - 1)]
        try:
            self._page.bring_to_front()
        except Exception as error:
            raise BrowserAgentError("The remaining tab could not be activated: " + str(error)) from error
        return {"closed_index": index, "remaining_tabs": len(pages) - 1}

    def reopen_closed_tab(self) -> dict[str, str]:
        if not self.last_closed_tab:
            page = self._active_page()
            before = [item for item in self._context.pages if not item.is_closed()]
            try:
                page.keyboard.press("Control+Shift+t")
                page.wait_for_timeout(500)
            except Exception as error:
                raise BrowserAgentError("Could not use the browser reopen-tab shortcut: " + str(error)) from error
            after = [item for item in self._context.pages if not item.is_closed()]
            if len(after) <= len(before):
                raise BrowserAgentError("The browser did not reopen a recently closed tab.")
            self._page = after[-1]
            return {"url": self._page.url, "title": self._page.title()}
        saved = self.last_closed_tab
        page = self._active_page()
        try:
            page = self._context.new_page()
            page.goto(saved["url"], wait_until="domcontentloaded", timeout=20000)
            if urlparse(page.url).hostname != urlparse(saved["url"]).hostname:
                page.close()
                raise BrowserAgentError("The reopened tab did not reach its previous website.")
            self._page = page
        except BrowserAgentError:
            raise
        except Exception as error:
            raise BrowserAgentError("Could not reopen the last tab: " + str(error)) from error
        self.last_closed_tab = None
        return {"url": page.url, "title": page.title()}

    def zoom(self, direction: str) -> dict[str, Any]:
        if direction not in ("in", "out", "reset"):
            raise ValueError("Zoom direction must be in, out, or reset.")
        page = self._active_page()
        zoom = page.evaluate("""(direction) => {
            const current = Number.parseInt(document.body.style.zoom || '100', 10) || 100;
            const next = direction === 'reset' ? 100 : Math.max(50, Math.min(200, current + (direction === 'in' ? 10 : -10)));
            document.body.style.zoom = `${next}%`;
            return next;
        }""", direction)
        return {"zoom_percent": zoom, "url": page.url}

    def browser_shortcut(self, action: str) -> dict[str, str]:
        shortcuts = {"history": "Control+h", "downloads": "Control+j", "bookmark": "Control+d"}
        if action not in shortcuts:
            raise ValueError("That browser shortcut is not supported.")
        page = self._active_page()
        try:
            page.keyboard.press(shortcuts[action])
        except Exception as error:
            raise BrowserAgentError("Could not use the browser " + action + " shortcut: " + str(error)) from error
        return {"action": action, "url": page.url, "title": page.title()}

    def find_on_page(self, text: str) -> dict[str, Any]:
        query = " ".join(str(text or "").split())
        if not query:
            raise ValueError("Tell me what text to find on this page.")
        page = self._active_page()
        body = page.locator("body").inner_text(timeout=5000)
        position = body.casefold().find(query.casefold())
        if position < 0:
            return {"found": False, "query": query, "url": page.url}
        start = max(0, position - 100)
        end = min(len(body), position + len(query) + 180)
        return {"found": True, "query": query, "excerpt": " ".join(body[start:end].split()), "url": page.url}

    def type_into_focused_element(self, text: str) -> dict[str, Any]:
        value = str(text or "")
        if not value:
            raise ValueError("Tell me what text to type.")
        page = self._active_page()
        try:
            active = page.locator(":focus").first
            details = active.evaluate("""(e) => ({
                tag: e.tagName.toLowerCase(),
                editable: Boolean(e.isContentEditable || ['INPUT','TEXTAREA'].includes(e.tagName) || e.getAttribute('role') === 'textbox'),
                type: (e.getAttribute('type') || '').toLowerCase(),
                value: 'value' in e ? e.value : (e.innerText || e.textContent || '')
            })""")
            if not details["editable"] or details["type"] == "password":
                raise BrowserAgentError("Focus a visible, non-password text field before asking me to type.")
            page.keyboard.insert_text(value)
            actual = active.evaluate("(e) => 'value' in e ? e.value : (e.innerText || e.textContent || '')")
            if not str(actual).endswith(value):
                raise BrowserAgentError("The focused field did not retain the typed text.")
            return {"characters": len(value), "submitted": False, "url": page.url}
        except BrowserAgentError:
            raise
        except Exception as error:
            raise BrowserAgentError("Could not type into the focused webpage field: " + str(error)) from error

    def close(self) -> None:
        if self._context is not None and self._owns_context:
            try:
                self._context.close()
            except Exception:
                pass
        self._context = None
        self._page = None
        self._owns_context = True
        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass
        self._playwright = None


__all__ = ["BrowserAgent", "BrowserAgentError"]
