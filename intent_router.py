"""Validated intent tools and offline phrase matching for the voice assistant."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from rapidfuzz import fuzz, process


class ToolArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SupportedCommandArguments(ToolArguments):
    command: str = Field(
        min_length=1,
        max_length=300,
        strip_whitespace=True,
        description="A single plain-English command understood by the existing local command router.",
    )


class SetPercentArguments(ToolArguments):
    percent: int = Field(ge=0, le=100, description="Target percentage, from 0 to 100.")


class DeltaArguments(ToolArguments):
    amount: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Percentage points to change, from 1 to 100; defaults to 10.",
    )


class OpenApplicationArguments(ToolArguments):
    application: str = Field(
        min_length=1, max_length=80,
        description="An application name supported by the local application allowlist.",
    )


class CreateFolderArguments(ToolArguments):
    name: str = Field(min_length=1, max_length=100, description="The new folder's name.")
    location: str | None = Field(
        default=None,
        description="A drive root such as D:\\, or Desktop, Documents, Downloads, Pictures, Music, or Videos.",
    )


class NoArguments(ToolArguments):
    pass


class ClarificationArguments(ToolArguments):
    question: str = Field(min_length=1, max_length=240, description="A short clarifying question.")


class BrowserUrlArguments(ToolArguments):
    url: str = Field(min_length=8, max_length=2048, description="An http or https page to open.")


class WebSearchArguments(ToolArguments):
    query: str = Field(min_length=1, max_length=300)
    site: Literal["google", "youtube", "linkedin"] = "google"


class YouTubeSearchArguments(ToolArguments):
    query: str = Field(min_length=1, max_length=300)
    play: bool = False


class YouTubeChannelSearchArguments(ToolArguments):
    query: str = Field(min_length=1, max_length=300)


class SocialOpenArguments(ToolArguments):
    platform: Literal["linkedin", "instagram", "facebook", "x", "youtube", "reddit", "tiktok"]


class SocialSearchArguments(ToolArguments):
    platform: Literal["linkedin", "instagram", "facebook", "x", "youtube", "reddit", "tiktok"]
    query: str = Field(min_length=1, max_length=300)
    category: Literal["all", "people", "companies", "jobs", "pages", "posts"] = "all"


class SocialDraftArguments(ToolArguments):
    platform: Literal["linkedin", "instagram", "facebook", "x"]
    content: str = Field(min_length=1, max_length=5000)
    image_path: str | None = Field(default=None, max_length=2048)
    image_path: str | None = Field(default=None, max_length=2048)


class SocialPublishArguments(ToolArguments):
    platform: Literal["linkedin", "instagram", "facebook", "x"]


class SocialMessageDraftArguments(ToolArguments):
    platform: Literal["linkedin", "instagram", "facebook", "x"]
    recipient: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=1, max_length=5000)


class SocialMessageSendArguments(ToolArguments):
    platform: Literal["linkedin", "instagram", "facebook", "x"]


class WindowsSettingsArguments(ToolArguments):
    page: Literal["main", "wifi", "network", "bluetooth", "sound", "display", "accessibility"]


class ElementDescriptionArguments(ToolArguments):
    description: str = Field(min_length=1, max_length=160)


class TypeTextArguments(ToolArguments):
    text: str = Field(min_length=1, max_length=1000)
    input_description: str = Field(default="search", min_length=1, max_length=100)


class ScrollArguments(ToolArguments):
    direction: Literal["up", "down"]


class BrowserHistoryArguments(ToolArguments):
    direction: Literal["back", "forward"]


class BrowserResultArguments(ToolArguments):
    index: int = Field(ge=1, le=12, description="One-based search-result number.")
    play: bool = False


class BrowserInputArguments(ToolArguments):
    description: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=1000)


class BrowserDownloadArguments(ToolArguments):
    description: str = Field(min_length=1, max_length=200)


class TabArguments(ToolArguments):
    index: int = Field(ge=0, le=50)


class MediaActionArguments(ToolArguments):
    action: Literal[
        "pause", "resume", "next", "previous", "restart", "fullscreen",
        "exit_fullscreen", "captions_on", "captions_off", "volume_up",
        "volume_down", "volume_mute", "volume_unmute", "skip_ad", "info",
    ]


class MediaSeekArguments(ToolArguments):
    seconds: int = Field(ge=-600, le=600)


class PlaybackSpeedArguments(ToolArguments):
    speed: float = Field(ge=0.25, le=2.0)


@dataclass(frozen=True)
class RegisteredTool:
    model: type[ToolArguments]
    handler: Callable[[dict[str, Any]], Any]
    description: str


class ToolRegistry:
    """Only registered, Pydantic-validated calls can reach application handlers."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(
        self,
        name: str,
        model: type[ToolArguments],
        handler: Callable[[dict[str, Any]], Any],
        description: str,
    ) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name):
            raise ValueError("Tool names must be simple lowercase identifiers.")
        if name in self._tools:
            raise ValueError(f"Tool {name!r} is already registered.")
        if not callable(handler):
            raise TypeError("A registered tool needs a callable handler.")
        self._tools[name] = RegisteredTool(model, handler, description)

    def contains(self, name: str) -> bool:
        return name in self._tools

    def invoke(self, name: str, arguments: dict[str, Any]) -> Any:
        tool = self._tools.get(name)
        if tool is None:
            raise ValueError("The requested action is not registered.")
        validated = tool.model.model_validate(arguments)
        return tool.handler(validated.model_dump())

    def gemini_declarations(self) -> list[dict[str, Any]]:
        def gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
            supported = {"type", "description", "properties", "required", "enum", "items", "format", "nullable"}
            cleaned = {key: value for key, value in schema.items() if key in supported}
            if "properties" in cleaned:
                cleaned["properties"] = {
                    key: gemini_schema(value)
                    for key, value in cleaned["properties"].items()
                }
            if "items" in cleaned and isinstance(cleaned["items"], dict):
                cleaned["items"] = gemini_schema(cleaned["items"])
            return cleaned

        declarations = []
        for name, tool in self._tools.items():
            declarations.append({
                "name": name,
                "description": tool.description,
                "parameters": gemini_schema(tool.model.model_json_schema()),
            })
        return declarations


def tool_result_succeeded(result: Any) -> bool:
    """Interpret a handler result without treating structured failures as success."""
    if result is None or result is False:
        return False
    if isinstance(result, dict):
        if result.get("requires_confirmation"):
            return False
        if result.get("success") is False:
            return False
        if str(result.get("status", "")).casefold() in {
            "failed", "error", "cancelled", "canceled", "needs_clarification",
            "requires_confirmation", "pending",
        }:
            return False
        if result.get("error"):
            return False
    return True


tool_registry = ToolRegistry()


def _normalized(text: str) -> str:
    value = " ".join(str(text or "").casefold().replace("%", " percent").split())
    value = value.strip(" .,!?:;")
    # Strip conversational framing while keeping the actual request intact. This
    # handles polite questions and wake-word openers across every registered intent.
    prefixes = (
        r"^(?:hey(?:\s+assistant)?|assistant)[, ]+",
        r"^(?:(?:could|can|would|will) you(?: please)?|please|kindly)\s+",
        r"^(?:i want you to|i would like you to|i need you to)\s+",
    )
    previous = None
    while value and previous != value:
        previous = value
        for pattern in prefixes:
            value = re.sub(pattern, "", value).strip()
        value = re.sub(r"\s+(?:please|for me|if you could)$", "", value).strip()
    value = re.sub(r"\?+$", "", value).strip()
    return value


_INCREASE_VOLUME_PHRASES = (
    "increase volume", "turn volume up", "turn up the volume", "make it louder",
    "up the volume", "up volume", "increase the the volume", "up the the volume",
    "raise the sound", "boost my volume", "increase sound", "turn the audio up",
    "make audio louder", "raise my volume",
)
_DECREASE_VOLUME_PHRASES = (
    "decrease volume", "turn volume down", "turn down the volume", "make it quieter",
    "down the volume", "down volume", "decrease the the volume", "down the the volume",
    "lower the sound", "reduce my volume", "decrease sound", "turn the audio down",
    "make audio quieter", "lower my volume",
)
_INCREASE_BRIGHTNESS_PHRASES = (
    "increase brightness", "turn brightness up", "turn up the brightness",
    "make the screen brighter", "brighten the screen", "raise screen brightness",
    "increase screen brightness", "make display brighter", "boost brightness",
    "raise the brightness",
)
_DECREASE_BRIGHTNESS_PHRASES = (
    "decrease brightness", "turn brightness down", "turn down the brightness",
    "make the screen dimmer", "dim the screen", "lower screen brightness",
    "decrease screen brightness", "make display dimmer", "reduce brightness",
    "lower the brightness",
)
_SCREENSHOT_PHRASES = (
    "take a screenshot", "take screenshot", "capture my screen", "capture the screen",
    "screenshot my screen", "save a screenshot", "grab a screenshot", "screen capture",
    "take a screen capture", "capture my display",
)
_SCREENSHOT_PHRASES += (
    "take a picture of my screen", "save my screen as an image",
)

_PHRASE_TO_TOOL: dict[str, tuple[str, dict[str, Any]]] = {}
for _phrase in _INCREASE_VOLUME_PHRASES:
    _PHRASE_TO_TOOL[_phrase] = ("increase_volume", {"amount": 10})
for _phrase in _DECREASE_VOLUME_PHRASES:
    _PHRASE_TO_TOOL[_phrase] = ("decrease_volume", {"amount": 10})
for _phrase in _INCREASE_BRIGHTNESS_PHRASES:
    _PHRASE_TO_TOOL[_phrase] = ("increase_brightness", {"amount": 10})
for _phrase in _DECREASE_BRIGHTNESS_PHRASES:
    _PHRASE_TO_TOOL[_phrase] = ("decrease_brightness", {"amount": 10})
for _phrase in _SCREENSHOT_PHRASES:
    _PHRASE_TO_TOOL[_phrase] = ("take_screenshot", {})

_STATIC_COMMANDS = {
    "open a new tab": "open a new tab",
    "open new tab": "open a new tab",
    "create new tab": "open a new tab",
    "new tab": "open a new tab",
    "close this tab": "close current tab",
    "close the tab": "close current tab",
    "close tab": "close current tab",
    "close current tab": "close current tab",
    "go back to search results": "go back",
    "go back": "go back",
    "browser back": "go back",
    "go forward": "go forward",
    "browser forward": "go forward",
    "refresh this page": "refresh page",
    "reload page": "refresh page",
    "maximize the window": "maximize window",
    "minimize the window": "minimize window",
    "restore the window": "restore window",
    "switch to the previous window": "switch to previous window",
    "show my desktop": "show desktop",
    "pause the video": "pause video",
    "pause the view": "pause video",
    "resume the video": "resume playback",
    "play the next song": "next video",
    "play the previous song": "previous video",
    "mute the audio": "mute sound",
    "unmute the audio": "unmute sound",
    "unmute the speaker": "unmute sound",
    "mute the speaker": "mute sound",
    "mute or unmute the speaker": "toggle mute",
    "switch the tab": "next browser tab",
    "switch tab": "next browser tab",
    "lock my pc": "lock computer",
    "show system information": "system information",
    "show me system information": "system information",
    "show wifi settings": "open wifi settings",
    "show wi-fi settings": "open wi-fi settings",
    "open wifi settings": "open wifi settings",
    "open wi-fi settings": "open wi-fi settings",
    "open bluetooth settings": "open bluetooth settings",
    "open network settings": "open network settings",
    "pause": "pause video",
    "pause the video": "pause video",
    "resume": "resume playback",
    "play": "resume playback",
    "increase playback speed": "increase playback speed",
    "turn captions on": "turn captions on",
    "enable captions": "turn captions on",
    "turn captions off": "turn captions off",
    "disable captions": "turn captions off",
    "pause it": "pause video",
    "stop playing": "pause video",
    "stop the video": "pause video",
    "pause the song": "pause video",
    "pause the music": "pause video",
    "hold on": "pause video",
    "continue": "resume playback",
    "continue playing": "resume playback",
    "resume it": "resume playback",
    "play it": "resume playback",
    "play again": "resume playback",
    "make it full screen": "make the video full screen",
    "make it fullscreen": "make the video full screen",
    "exit full screen": "exit fullscreen",
    "large the screen": "make the video full screen",
    "large screen": "make the video full screen",
    "large the video": "make the video full screen",
    "make the screen larger": "make the video full screen",
    "maximize the screen": "make the video full screen",
    "minimize the screen": "exit fullscreen",
    "minimize screen": "exit fullscreen",
    "make the screen smaller": "exit fullscreen",
    "play another one": "play another song",
    "play another song": "play another song",
    "play a different version": "play different version",
    "stop the music": "pause video",
    "stop the song": "pause video",
    "show me all running apps": "show me all running applications",
    "list running applications": "show running applications",
    "show all open applications": "show running applications",
    "go to the previous tab": "previous browser tab",
    "switch to previous tab": "previous browser tab",
    "switch to the previous tab": "previous browser tab",
    "go to next tab": "next browser tab",
    "next tab": "next browser tab",
    "switch to next tab": "next browser tab",
    "switch to the next tab": "next browser tab",
    "previous tab": "previous browser tab",
    "go to previous tab": "previous browser tab",
    "create a new tab": "open a new tab",
}
for _phrase, _command in _STATIC_COMMANDS.items():
    _PHRASE_TO_TOOL[_phrase] = ("route_supported_command", {"command": _command})

_CHOICES = tuple(_PHRASE_TO_TOOL)


def _youtube_query(value: str) -> str:
    """Correct common speech-to-text variants in the user's YouTube query."""
    query = " ".join(value.split()).strip()
    query = re.sub(r"\barjit(?:\s+singh?)?\b", "Arijit Singh", query, flags=re.IGNORECASE)
    return query


def _resolve_parameterized(text: str) -> tuple[str, dict[str, Any]] | None:
    if text == "open that view":
        return "browser_open_result", {"index": 1, "play": False}
    settings_match = re.fullmatch(r"(?:open|show) (?:windows )?(wifi|wi-fi|network|bluetooth|sound|display|accessibility) settings", text)
    if settings_match:
        page = "wifi" if settings_match.group(1) in ("wifi", "wi-fi") else settings_match.group(1)
        return "open_windows_settings", {"page": page}
    if text in ("system information", "show system information", "what are my system specs", "tell me about this pc"):
        return "get_system_information", {}

    match = re.fullmatch(r"(?:prepare|draft|write) (?:a )?(linkedin|instagram|facebook|twitter|x) message to (.+?) (?:saying|with the text) (.+)", text)
    if match:
        platform = "x" if match.group(1) == "twitter" else match.group(1)
        return "social_draft_message", {
            "platform": platform,
            "recipient": match.group(2).strip(),
            "content": match.group(3).strip(),
        }

    match = re.fullmatch(r"(?:write|draft|prepare|compose) (?:a )?(linkedin|instagram|facebook|twitter|x) (?:social )?(?:post|update) (?:about|on) (.+)", text)
    if match:
        platform = "x" if match.group(1) == "twitter" else match.group(1)
        topic = match.group(2).strip().rstrip(".")
        content = "Excited to share my latest project: " + topic + ". I'm proud of the work behind it and looking forward to sharing what I learn next."
        return "social_draft_post", {"platform": platform, "content": content}

    match = re.fullmatch(r"(?:search|find) (?:for )?(.+?) youtube channels?", text)
    reverse_channel_match = re.fullmatch(r"search youtube channels? (?:for )?(.+)", text)
    if match or reverse_channel_match:
        query = (match.group(1) if match else reverse_channel_match.group(1)).strip()
        return "youtube_channel_search", {"query": query}

    channel_match = re.fullmatch(r"(?:open|find|search for) (?:the )?(?:youtube )?channel (?:called |named )?(.+)", text)
    if channel_match:
        return "youtube_channel_search", {"query": channel_match.group(1).strip()}

    match = re.fullmatch(r"(?:search|find) (?:for )?(.+?) (?:on|in) (linkedin|instagram|facebook|twitter|x|reddit|tiktok)", text)
    reverse_match = re.fullmatch(r"(?:search|find) (linkedin|instagram|facebook|twitter|x|reddit|tiktok) (?:for )?(.+)", text)
    if match or reverse_match:
        platform = (match.group(2) if match else reverse_match.group(1))
        query = (match.group(1) if match else reverse_match.group(2)).strip()
        category = "jobs" if re.search(r"\b(jobs?|positions?|vacancies)\b", query, re.I) and platform == "linkedin" else "people" if re.search(r"\b(people|person|profiles?)\b", query, re.I) and platform == "linkedin" else "all"
        return "social_search", {"platform": "x" if platform == "twitter" else platform, "query": query, "category": category}

    page_find_match = re.fullmatch(r"(?:find|search) (?:for )?(.+?) on this page", text)
    if page_find_match:
        return "route_supported_command", {"command": "find on page " + page_find_match.group(1).strip()}

    youtube_home_match = re.fullmatch(
        r"(?:(?:open|launch|start|go to|take me to|show me|return to|go back to) "
        r"(?:the )?youtube(?:\.com)? (?:home(?: page)?|homepage)|go home on youtube)",
        text,
    )
    if youtube_home_match:
        return "browser_open_url", {"url": "https://www.youtube.com/"}

    site_match = re.fullmatch(
        r"(?:open|launch|start|go to|take me to) (?:the )?(youtube|google)(?:\.com)?",
        text,
    )
    if site_match:
        site = site_match.group(1)
        urls = {
            "youtube": "https://www.youtube.com", "google": "https://www.google.com",
            "linkedin": "https://www.linkedin.com", "instagram": "https://www.instagram.com",
            "facebook": "https://www.facebook.com", "twitter": "https://x.com", "x": "https://x.com",
            "reddit": "https://www.reddit.com", "tiktok": "https://www.tiktok.com",
        }
        return "browser_open_url", {"url": urls[site]}

    if text in ("i cannot hear properly", "i can't hear properly", "i can barely hear"):
        return "increase_volume", {"amount": 10}

    match = re.fullmatch(r"(?:go to|open|show me) (?:the )?(?:drive )?([a-z]) (?:drive|disk)", text)
    if match:
        return "route_supported_command", {"command": "open drive " + match.group(1)}

    match = re.fullmatch(r"(?:open|play|watch|find) (?:the )?video (?:called |named |titled )?(.+)", text)
    if match:
        return "youtube_search", {"query": match.group(1).strip(), "play": True}

    match = re.fullmatch(r"(?:open|play|watch) (?:the )?song (?:(?:called|named|titled|of|by|from) )?(.+)", text)
    if match:
        return "youtube_search", {"query": _youtube_query(match.group(1)), "play": True}

    if text in ("i want to watch something on youtube", "take me to youtube"):
        return "browser_open_url", {"url": "https://www.youtube.com"}

    match = re.fullmatch(r"open youtube and (?:play|search for) (.+)", text)
    if match:
        return "youtube_search", {"query": match.group(1).strip(), "play": text.startswith("open youtube and play ")}

    if text in ("resume playing", "resume the video", "resume playback"):
        return "youtube_media_action", {"action": "resume"}
    if text in ("pause the video", "pause"):
        return "youtube_media_action", {"action": "pause"}

    if text in ("what page is this", "what website is open", "which tab is this"):
        return "browser_active_page", {}

    if text in ("read this page", "read the page", "inspect this page", "what is on this page"):
        return "browser_inspect_page", {}

    if text in ("take a screenshot of this page", "screenshot this webpage", "capture the browser page"):
        return "browser_screenshot", {}

    if text in ("refresh", "refresh page", "refresh the page", "reload", "reload page"):
        return "browser_refresh", {}

    if text in ("open the first one", "open the first result", "open first result", "open the first video"):
        return "browser_open_result", {"index": 1, "play": False}
    if text in (
        "open that video", "open that video on youtube", "open the video on the youtube home page",
        "open a video from the youtube home page", "open the first recommended video",
    ):
        return "browser_open_result", {"index": 1, "play": False}
    if text in ("play that video", "play the first recommended video"):
        return "browser_open_result", {"index": 1, "play": True}
    if text in ("play the first video", "play first video", "play the first result"):
        return "browser_open_result", {"index": 1, "play": True}
    if text in ("play the first one", "play first one", "open the first one"):
        return "browser_open_result", {"index": 1, "play": text.startswith("play")}
    if text in ("open the second one", "open the second result", "open the second video"):
        return "browser_open_result", {"index": 2, "play": False}
    if text in ("play the second video", "play second video", "play the second result"):
        return "browser_open_result", {"index": 2, "play": True}
    if text in ("open the official website", "open official website"):
        return "browser_open_result", {"index": 1, "play": False}

    match = re.fullmatch(r"(?:open|play) (?:the )?(first|second|third|fourth|fifth) (?:one|result|video)", text)
    if match:
        index = ("first", "second", "third", "fourth", "fifth").index(match.group(1)) + 1
        return "browser_open_result", {"index": index, "play": text.startswith("play ")}

    if text in (
        "increase volume", "turn up the volume", "volume up", "increase the sound",
        "make it louder", "make the video louder", "sound up",
        "turn up the video volume", "increase video volume",
        "up the youtube volume", "increase youtube volume", "turn up youtube volume",
        "increase the youtube sound", "turn up the youtube sound", "up youtube sound",
    ):
        return "youtube_media_action", {"action": "volume_up"}
    if text in (
        "decrease volume", "turn down the volume", "volume down", "decrease the sound",
        "make it quieter", "make the video quieter", "sound down",
        "turn down the video volume", "decrease video volume",
        "down the youtube volume", "decrease youtube volume", "turn down youtube volume",
        "decrease the youtube sound", "turn down the youtube sound", "down youtube sound",
    ):
        return "youtube_media_action", {"action": "volume_down"}
    if text in (
        "skip the ad", "skip ad", "skip this ad", "skip this advertisement", "skip ads",
        "skip the advert", "skip the advertisement", "skip the youtube ad", "skip youtube ad",
    ):
        return "youtube_media_action", {"action": "skip_ad"}
    if text in (
        "mute youtube", "mute the sound", "mute sound", "mute video", "mute the video",
        "mute youtube video", "mute the youtube video",
    ):
        return "youtube_media_action", {"action": "volume_mute"}
    if text in (
        "unmute youtube", "unmute the sound", "turn sound on", "turn the sound on",
        "restore volume", "unmute the video", "unmute youtube video", "unmute the youtube video",
    ):
        return "youtube_media_action", {"action": "volume_unmute"}

    search_this_match = re.fullmatch(r"search this on youtube\s*:?\s*(.+)", text)
    if search_this_match:
        return "youtube_search", {"query": search_this_match.group(1).strip(), "play": False}

    match = re.fullmatch(
        r"(?:search|find) (?:for )?(.+?) (?:on youtube|youtube videos?)"
        r"(?: and play (?:the )?(?:first|top) (?:video|result))?",
        text,
    )
    if match:
        play = " and play " in text
        query = re.sub(
            r" and play (?:the )?(?:first|top) (?:video|result)$", "",
            match.group(1).strip(),
        )
        return "youtube_search", {"query": query, "play": play}

    match = re.fullmatch(
        r"(?:search|find) (?:for )?(.+?) and play (?:the )?(?:first|top) (?:video|result)",
        text,
    )
    if match:
        return "youtube_search", {"query": match.group(1).strip(), "play": True}

    match = re.fullmatch(r"(?:set (?:the )?playback speed(?: to)? |play at |increase playback speed to )(\d(?:\.\d)?)(?:x| times)?", text)
    if match:
        return "youtube_set_playback_speed", {"speed": float(match.group(1))}

    match = re.fullmatch(r"(?:skip|go forward|move forward) (\d{1,3}) seconds?", text)
    if match:
        return "youtube_seek", {"seconds": int(match.group(1))}

    match = re.fullmatch(r"(?:go back|rewind|move back) (\d{1,3}) seconds?", text)
    if match:
        return "youtube_seek", {"seconds": -int(match.group(1))}

    if text in ("set playback speed to normal", "normal playback speed", "play at normal speed"):
        return "youtube_set_playback_speed", {"speed": 1.0}

    match = re.fullmatch(
        r"(?:set|make|put|change) (?:the )?(?:pc )?volume (?:to )?(\d{1,3})(?: percent)?",
        text,
    )
    if match:
        return "set_volume", {"percent": int(match.group(1))}

    match = re.fullmatch(
        r"(?:set|make|put|change) (?:the )?(?:screen )?brightness (?:to )?(\d{1,3})(?: percent)?",
        text,
    )
    if match:
        return "set_brightness", {"percent": int(match.group(1))}

    match = re.fullmatch(
        r"(?:increase|raise|boost|turn up|make .+? louder) (?:the )?(?:pc )?(?:volume|sound|audio)"
        r"(?: by)?(?: (\d{1,3})(?: percent)?)?",
        text,
    )
    if match:
        return "increase_volume", {"amount": int(match.group(1) or 10)}

    match = re.fullmatch(
        r"(?:decrease|lower|reduce|turn down|make .+? quieter) (?:the )?(?:pc )?(?:volume|sound|audio)"
        r"(?: by)?(?: (\d{1,3})(?: percent)?)?",
        text,
    )
    if match:
        return "decrease_volume", {"amount": int(match.group(1) or 10)}

    match = re.fullmatch(
        r"(?:increase|raise|boost|turn up) (?:the )?(?:screen )?brightness"
        r"(?: by)?(?: (\d{1,3})(?: percent)?)?",
        text,
    )
    if match:
        return "increase_brightness", {"amount": int(match.group(1) or 10)}

    match = re.fullmatch(
        r"(?:decrease|lower|reduce|turn down|dim) (?:the )?(?:screen )?brightness"
        r"(?: by)?(?: (\d{1,3})(?: percent)?)?",
        text,
    )
    if match:
        return "decrease_brightness", {"amount": int(match.group(1) or 10)}

    match = re.fullmatch(r"(?:open|launch|start|run) (?:my )?(.+?)(?: application| app)?", text)
    if match:
        app = match.group(1).strip()
        app_aliases = {
            "google chrome": "chrome",
            "chrome": "chrome",
            "microsoft edge": "edge",
            "edge": "edge",
            "browser": "browser",
            "web browser": "browser",
            "vs code": "code",
            "visual studio code": "code",
            "code editor": "code",
            "vscode": "code",
        }
        if app in app_aliases:
            return "open_application", {"application": app_aliases[app]}

    match = re.fullmatch(
        r"(?:create|make) (?:a )?(?:new )?folder (?:called|named|with the name )(.+?) "
        r"(?:in|on) (?:drive )?([a-z])(?: drive)?",
        text,
    )
    if match:
        return "create_folder", {"name": match.group(1).strip(), "location": match.group(2).upper() + ":\\"}

    match = re.fullmatch(
        r"(?:create|make) (?:a )?(?:new )?folder (?:called|named|with the name )(.+?) "
        r"(?:in|inside|on) (?:my )?(desktop|documents|downloads|pictures|music|videos)",
        text,
    )
    if match:
        return "create_folder", {"name": match.group(1).strip(), "location": match.group(2)}

    match = re.fullmatch(
        r"(?:create|make) (?:a )?(?:new )?folder (?:called|named|with the name )(.+?) "
        r"(?:inside|in) (?:it|that|there|this folder|the current folder)",
        text,
    )
    if match:
        return "create_folder", {"name": match.group(1).strip(), "location": "current"}

    match = re.fullmatch(
        r"(?:create|make) (?:a )?(?:new )?folder (?:called|named|with the name )(.+)",
        text,
    )
    if match:
        return "create_folder", {"name": match.group(1).strip(), "location": "current"}

    match = re.fullmatch(
        r"(?:i need|i want|make me|create for me) (?:a )?(?:new )?folder (?:in|on) "
        r"(?:local disk |local )?(?:drive )?([a-z])(?: drive| disk)?",
        text,
    )
    if match:
        return "route_supported_command", {
            "command": "create folder in drive " + match.group(1).upper(),
        }

    match = re.fullmatch(
        r"(?:open|start|launch|go to) (?:my )?(facebook|linkedin|instagram|twitter|x|github|reddit|tiktok)"
        r"(?: account| profile| page)?",
        text,
    )
    if match:
        return "route_supported_command", {"command": "open " + match.group(1)}

    match = re.fullmatch(
        r"close (?:the )?(?:application )?(chrome|google chrome|edge|microsoft edge|firefox|mozilla firefox|"
        r"vs code|visual studio code|code editor|notepad|calculator|spotify|whatsapp|file explorer)",
        text,
    )
    if match:
        return "route_supported_command", {"command": "close " + match.group(1)}

    if text in ("play the next song", "play next song", "play the next video"):
        return "youtube_media_action", {"action": "next"}
    if text in ("play the previous song", "play previous song", "go back to the previous song"):
        return "youtube_media_action", {"action": "previous"}

    match = re.fullmatch(
        r"(?:play|put on|listen to) (?:me )?(?:a |some )?(?:songs?|music) "
        r"(?:of|by|from) (.+)",
        text,
    )
    if match:
        return "youtube_search", {"query": match.group(1).strip(), "play": True}

    match = re.fullmatch(r"play (?:a )?song (?:of|by|from) (.+)", text)
    if match:
        return "youtube_search", {"query": match.group(1).strip(), "play": True}

    match = re.fullmatch(
        r"(?:open|play|watch|show)(?: me)? (?:a |the )?(.+?) (?:video|videos)",
        text,
    )
    if match:
        query = match.group(1).strip()
        if query:
            return "youtube_search", {"query": _youtube_query(query), "play": True}

    match = re.fullmatch(r"(?:open|play|watch) (?:the )?(.+?) songs?", text)
    if match:
        query = _youtube_query(match.group(1))
        if query and not re.match(r"(?:a |the )?playlist\b", query):
            return "youtube_search", {"query": query + " songs", "play": True}

    match = re.fullmatch(
        r"(?:open|play|watch)(?: me)? (?:a |the )?(?:video|videos) "
        r"(?:about|of|by|on) (.+)",
        text,
    )
    if match:
        return "youtube_search", {"query": match.group(1).strip(), "play": True}

    match = re.fullmatch(r"(?:find|search for) (?:the )?(?:song|video|playlist) (.+)", text)
    if match:
        return "youtube_search", {"query": match.group(1).strip(), "play": False}

    match = re.fullmatch(r"(?:find|search for) (?:some )?videos? (?:about|on|for) (.+)", text)
    if match:
        return "youtube_search", {"query": match.group(1).strip(), "play": False}

    match = re.fullmatch(r"(?:find|search for) (?:a |the )?playlist (?:of|for|with) (.+)", text)
    if match:
        return "youtube_search", {
            "query": match.group(1).strip() + " playlist",
            "play": False,
        }

    match = re.fullmatch(r"(?:play|open) (?:a |the )?playlist (?:of|for|with) (.+)", text)
    if match:
        return "youtube_search", {
            "query": match.group(1).strip() + " playlist",
            "play": True,
        }

    match = re.fullmatch(
        r"(?:search|find) (?:for )?(.+?) (?:tutorials?|tutorial videos)",
        text,
    )
    if match:
        return "youtube_search", {"query": match.group(1).strip() + " tutorials", "play": False}

    match = re.fullmatch(
        r"(?:search|find) (?:for )?(.+?) videos? (?:about|on|for) (.+)",
        text,
    )
    if match:
        return "youtube_search", {
            "query": match.group(1).strip() + " " + match.group(2).strip(),
            "play": False,
        }

    match = re.fullmatch(r"(?:search|find) (?:for )?(.+?) videos?", text)
    if match:
        return "youtube_search", {"query": match.group(1).strip() + " videos", "play": False}

    match = re.fullmatch(
        r"(?:play|find) (?:the )?(latest|newest|recent) (?:song|video) by (.+)",
        text,
    )
    if match:
        action = "play " if text.startswith("play ") else ""
        return "youtube_search", {
            "query": match.group(1) + " " + match.group(2).strip(),
            "play": bool(action),
        }

    match = re.fullmatch(r"search google (?:for )?(.+)", text)
    if match:
        return "browser_search", {"query": match.group(1).strip(), "site": "google"}

    match = re.fullmatch(r"(?:find|search for) (.+)", text)
    if match:
        return "browser_search", {"query": match.group(1).strip(), "site": "google"}

    match = re.fullmatch(r"(?:search|google) (?:for )?(.+)", text)
    if match:
        return "browser_search", {"query": match.group(1).strip(), "site": "google"}

    match = re.fullmatch(r"(?:put on|play) (?:some )?(.+?) (?:songs?|music)", text)
    if match:
        query = match.group(1).strip()
        if query not in ("another", "different"):
            return "youtube_search", {"query": query, "play": True}

    match = re.fullmatch(r"i want to listen to (.+)", text)
    if match:
        return "youtube_search", {"query": match.group(1).strip(), "play": True}

    match = re.fullmatch(r"open (?:a |an )?(.+?) playlist", text)
    if match:
        return "youtube_search", {"query": match.group(1).strip(), "play": True}

    match = re.fullmatch(
        r"(?:search|find) (?:for )?(.+?) and play (?:the )?(?:first|top) (?:video|result)",
        text,
    )
    if match:
        return "youtube_search", {"query": match.group(1).strip(), "play": True}

    match = re.fullmatch(r"(?:now )?play (?:some )?(.+?)(?: songs?| music)?", text)
    if match and match.group(1) not in (
        "another one", "another song", "a different version", "different version",
    ):
        query = match.group(1).strip()
        if query:
            return "youtube_search", {"query": query, "play": True}

    match = re.fullmatch(
        r"(?:search|find|show me) (?:for )?(.+?) (?:on youtube|youtube videos)"
        r"(?: and play (?:the )?(?:first|top) (?:video|result))?",
        text,
    )
    if match:
        return "youtube_search", {
            "query": match.group(1).strip(),
            "play": "play " in text,
        }

    media_actions = {
        "pause video": "pause",
        "resume playback": "resume",
        "next video": "next",
        "previous video": "previous",
        "make the video full screen": "fullscreen",
        "fullscreen": "fullscreen",
        "exit fullscreen": "exit_fullscreen",
        "restart the video": "restart",
        "what is playing": "info",
        "turn captions on": "captions_on",
        "enable captions": "captions_on",
        "turn captions off": "captions_off",
        "disable captions": "captions_off",
        "play another song": "next",
        "stop playing": "pause",
        "play again": "resume",
        "play different version": "next",
        "open the next video": "next",
    }
    if text in media_actions:
        return "youtube_media_action", {"action": media_actions[text]}
    match = re.fullmatch(r"(?:write|leave|add) (?:a )?comment(?: saying| that says| with the text) (.+)", text)
    if match:
        return "browser_fill_element", {"description": "comment", "text": match.group(1).strip()}

    control_actions = (
        (r"(?:like|unlike) (?:(?:the|this) )?(?:post|video)", lambda value: value.split()[0].title()),
        (r"(?:follow|unfollow) (?:this )?(?:account|person|profile)", lambda value: value.split()[0].title()),
        (r"(?:subscribe|unsubscribe) (?:to )?(?:(?:the|this) )?(?:channel|account)", lambda value: value.split()[0].title()),
        (r"add (?:this )?video to watch later", lambda _value: "Save to Watch later"),
        (r"share (?:this )?(?:post|video)", lambda _value: "Share"),
    )
    for pattern, describe in control_actions:
        if re.fullmatch(pattern, text):
            return "browser_click_element", {"description": describe(text)}

    if text in ("reopen closed tab", "reopen the closed tab", "restore closed tab", "open the last closed tab"):
        return "route_supported_command", {"command": "reopen closed tab"}
    if text in ("open browser history", "show browser history", "open chrome history", "show my browsing history"):
        return "route_supported_command", {"command": "open browser history"}
    if text in ("open downloads", "open browser downloads", "show downloads"):
        return "route_supported_command", {"command": "open browser downloads"}
    if text in ("bookmark this page", "bookmark the page", "save this page as a bookmark"):
        return "route_supported_command", {"command": "bookmark this page"}
    if text in ("zoom in", "zoom out", "reset zoom"):
        return "route_supported_command", {"command": text}
    match = re.fullmatch(r"(?:find|search) (?:for )?(.+?) on this page", text)
    if match:
        return "route_supported_command", {"command": "find on page " + match.group(1).strip()}

    if text == "increase playback speed":
        return "youtube_set_playback_speed", {"speed": 1.25}

    match = re.fullmatch(r"(?:click|press) (?:the )?(.+)", text)
    if match:
        return "browser_click_element", {"description": match.group(1).strip()}

    if text in ("continue with google", "continue with google account", "sign in with google", "sign in using google"):
        return "browser_click_element", {"description": "Continue with Google"}

    if text in ("open my subscriptions", "open youtube subscriptions", "show my subscriptions"):
        return "browser_click_element", {"description": "Subscriptions"}

    return None


def resolve_fuzzy_intent(command: str, *, score_cutoff: int = 88) -> dict[str, Any] | None:
    """Match safe known expressions; dynamic values are parsed before fuzzy matching."""
    normalized = _normalized(command)
    parameterized = _resolve_parameterized(normalized)
    if parameterized:
        name, arguments = parameterized
        return {"name": name, "arguments": arguments}

    match = re.fullmatch(r"(?:get|what is|tell me) (?:the )?brightness", normalized)
    if match:
        return {"name": "route_supported_command", "arguments": {"command": "get brightness"}}

    if not _CHOICES:
        return None
    result = process.extractOne(normalized, _CHOICES, scorer=fuzz.WRatio, score_cutoff=score_cutoff)
    if result is None:
        return None
    phrase = result[0]
    name, arguments = _PHRASE_TO_TOOL[phrase]
    return {"name": name, "arguments": dict(arguments)}


def invoke_fuzzy_intent(command: str) -> Any:
    intent = resolve_fuzzy_intent(command)
    if intent is None:
        return None
    return tool_registry.invoke(intent["name"], intent["arguments"])


__all__ = [
    "BrowserDownloadArguments",
    "BrowserInputArguments",
    "BrowserResultArguments",
    "BrowserUrlArguments",
    "BrowserHistoryArguments",
    "ClarificationArguments",
    "CreateFolderArguments",
    "DeltaArguments",
    "ElementDescriptionArguments",
    "MediaActionArguments",
    "MediaSeekArguments",
    "NoArguments",
    "OpenApplicationArguments",
    "PlaybackSpeedArguments",
    "ScrollArguments",
    "SocialOpenArguments",
    "SocialDraftArguments",
    "SocialPublishArguments",
    "SocialMessageDraftArguments",
    "SocialMessageSendArguments",
    "SocialSearchArguments",
    "SetPercentArguments",
    "SupportedCommandArguments",
    "TabArguments",
    "ToolArguments",
    "ToolRegistry",
    "TypeTextArguments",
    "WebSearchArguments",
    "YouTubeSearchArguments",
    "YouTubeChannelSearchArguments",
    "WindowsSettingsArguments",
    "invoke_fuzzy_intent",
    "resolve_fuzzy_intent",
    "tool_registry",
]
