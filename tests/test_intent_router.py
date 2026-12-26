import unittest
from unittest.mock import patch

import intent_router
import main


class IntentResolutionTests(unittest.TestCase):
    def test_structured_tool_failures_are_not_reported_as_success(self):
        for result in (
            None,
            False,
            {"success": False, "details": "not found"},
            {"status": "failed", "error": "not found"},
            {"requires_confirmation": True},
        ):
            with self.subTest(result=result):
                self.assertFalse(intent_router.tool_result_succeeded(result))
        self.assertFalse(intent_router.tool_result_succeeded({"status": "needs_clarification"}))
        self.assertTrue(intent_router.tool_result_succeeded({"title": "Loaded page"}))
        self.assertTrue(intent_router.tool_result_succeeded(True))

    def test_tool_registry_rejects_duplicate_or_invalid_tool_names(self):
        registry = intent_router.ToolRegistry()
        registry.register("sample", intent_router.NoArguments, lambda _args: True, "sample")
        with self.assertRaises(ValueError):
            registry.register("sample", intent_router.NoArguments, lambda _args: True, "duplicate")
        with self.assertRaises(ValueError):
            registry.register("run shell", intent_router.NoArguments, lambda _args: True, "invalid")

    def assert_tool(self, phrase, name, arguments):
        result = intent_router.resolve_fuzzy_intent(phrase)
        self.assertIsNotNone(result, phrase)
        self.assertEqual(result["name"], name, phrase)
        self.assertEqual(result["arguments"], arguments, phrase)
        self.assertTrue(intent_router.tool_registry.contains(name), phrase)
        with patch.object(intent_router.tool_registry, "invoke", return_value=True) as invoke:
            self.assertTrue(intent_router.invoke_fuzzy_intent(phrase))
        invoke.assert_called_once_with(name, arguments)

    def test_ten_volume_increase_expressions(self):
        examples = (
            ("increase volume", 10),
            ("turn volume up", 10),
            ("turn up the volume", 10),
            ("make it louder", 10),
            ("raise the sound", 10),
            ("boost my volume", 10),
            ("increase sound", 10),
            ("turn the audio up", 10),
            ("make audio louder", 10),
            ("increase sound by 20%", 20),
        )
        for phrase, amount in examples:
            with self.subTest(phrase=phrase):
                self.assert_tool(phrase, "increase_volume", {"amount": amount})

    def test_ten_volume_decrease_expressions(self):
        examples = (
            ("decrease volume", 10),
            ("turn volume down", 10),
            ("turn down the volume", 10),
            ("make it quieter", 10),
            ("lower the sound", 10),
            ("reduce my volume", 10),
            ("decrease sound", 10),
            ("turn the audio down", 10),
            ("make audio quieter", 10),
            ("lower sound by 20 percent", 20),
        )
        for phrase, amount in examples:
            with self.subTest(phrase=phrase):
                self.assert_tool(phrase, "decrease_volume", {"amount": amount})

    def test_ten_set_volume_expressions(self):
        examples = (
            "set volume to 60%",
            "set the volume to 60 percent",
            "make volume 60",
            "make the volume 60 percent",
            "put volume to 60",
            "put the volume 60 percent",
            "change volume to 60",
            "change the volume to 60 percent",
            "set pc volume 60",
            "set volume 60 percent",
        )
        for phrase in examples:
            with self.subTest(phrase=phrase):
                self.assert_tool(phrase, "set_volume", {"percent": 60})

    def test_ten_application_launch_expressions(self):
        examples = (
            ("open Chrome", "chrome"),
            ("launch Google Chrome", "chrome"),
            ("start Chrome", "chrome"),
            ("open my browser", "browser"),
            ("launch browser", "browser"),
            ("start web browser", "browser"),
            ("open VS Code", "code"),
            ("launch code editor", "code"),
            ("start Visual Studio Code", "code"),
            ("open vscode", "code"),
        )
        for phrase, application in examples:
            with self.subTest(phrase=phrase):
                self.assert_tool(phrase, "open_application", {"application": application})

    def test_ten_folder_creation_expressions(self):
        examples = (
            ("create folder called Projects in drive D", "D:\\"),
            ("make folder named Projects in drive D", "D:\\"),
            ("create a new folder called Projects in drive D", "D:\\"),
            ("make a folder named Projects in drive D", "D:\\"),
            ("create folder with the name Projects in drive D", "D:\\"),
            ("make a new folder called Projects in D drive", "D:\\"),
            ("create folder called Projects on drive D", "D:\\"),
            ("make folder named Projects in desktop", "desktop"),
            ("create a new folder called Projects in documents", "documents"),
            ("make folder named Projects inside downloads", "downloads"),
        )
        for phrase, location in examples:
            with self.subTest(phrase=phrase):
                self.assert_tool(
                    phrase, "create_folder", {"name": "projects", "location": location},
                )

    def test_ten_brightness_increase_expressions(self):
        examples = (
            ("increase brightness", 10),
            ("turn brightness up", 10),
            ("turn up the brightness", 10),
            ("make the screen brighter", 10),
            ("brighten the screen", 10),
            ("raise screen brightness", 10),
            ("increase screen brightness", 10),
            ("make display brighter", 10),
            ("boost brightness", 10),
            ("raise brightness by 20 percent", 20),
        )
        for phrase, amount in examples:
            with self.subTest(phrase=phrase):
                self.assert_tool(phrase, "increase_brightness", {"amount": amount})

    def test_ten_brightness_decrease_expressions(self):
        examples = (
            ("decrease brightness", 10),
            ("turn brightness down", 10),
            ("turn down the brightness", 10),
            ("make the screen dimmer", 10),
            ("dim the screen", 10),
            ("lower screen brightness", 10),
            ("decrease screen brightness", 10),
            ("make display dimmer", 10),
            ("reduce brightness", 10),
            ("lower brightness by 20 percent", 20),
        )
        for phrase, amount in examples:
            with self.subTest(phrase=phrase):
                self.assert_tool(phrase, "decrease_brightness", {"amount": amount})

    def test_ten_set_brightness_expressions(self):
        examples = (
            "set brightness to 60%",
            "set the brightness to 60 percent",
            "set screen brightness 60",
            "make brightness 60 percent",
            "put brightness to 60",
            "put screen brightness 60 percent",
            "change brightness to 60",
            "change the screen brightness to 60 percent",
            "set brightness 60",
            "make the brightness 60 percent",
        )
        for phrase in examples:
            with self.subTest(phrase=phrase):
                self.assert_tool(phrase, "set_brightness", {"percent": 60})

    def test_ten_screenshot_expressions(self):
        examples = (
            "take a screenshot",
            "take screenshot",
            "capture my screen",
            "capture the screen",
            "screenshot my screen",
            "save a screenshot",
            "grab a screenshot",
            "screen capture",
            "take a screen capture",
            "capture my display",
        )
        for phrase in examples:
            with self.subTest(phrase=phrase):
                self.assert_tool(phrase, "take_screenshot", {})

    def test_ten_social_and_browser_open_expressions(self):
        examples = (
            ("open facebook", "open facebook"),
            ("open my facebook profile", "open facebook"),
            ("go to instagram", "open instagram"),
            ("launch instagram", "open instagram"),
            ("open twitter", "open twitter"),
            ("open X", "open x"),
            ("go to github", "open github"),
            ("open linkedin", "open linkedin"),
            ("start facebook", "open facebook"),
            ("launch linkedin profile", "open linkedin"),
        )
        for phrase, command in examples:
            with self.subTest(phrase=phrase):
                self.assert_tool(
                    phrase, "route_supported_command", {"command": command},
                )

    def test_social_searches_extract_platform_and_category(self):
        cases = {
            "search LinkedIn for frontend developer jobs": ("linkedin", "frontend developer jobs", "jobs"),
            "find people on Instagram": ("instagram", "people", "all"),
            "search posts on X": ("x", "posts", "all"),
        }
        for phrase, expected in cases.items():
            with self.subTest(phrase=phrase):
                result = intent_router.resolve_fuzzy_intent(phrase)
                self.assertEqual(result["name"], "social_search")
                self.assertEqual(
                    (result["arguments"]["platform"], result["arguments"]["query"], result["arguments"]["category"]),
                    expected,
                )

    def test_social_drafts_and_windows_tools_are_structured(self):
        message = intent_router.resolve_fuzzy_intent("prepare a LinkedIn message to Alex saying hello")
        self.assertEqual(message["name"], "social_draft_message")
        self.assertEqual(message["arguments"], {
            "platform": "linkedin", "recipient": "alex", "content": "hello",
        })
        channel = intent_router.resolve_fuzzy_intent("search YouTube channels for Python")
        self.assertEqual(channel, {"name": "youtube_channel_search", "arguments": {"query": "python"}})
        settings = intent_router.resolve_fuzzy_intent("open Bluetooth settings")
        self.assertEqual(settings, {"name": "open_windows_settings", "arguments": {"page": "bluetooth"}})

    def test_social_drafts_and_windows_tools_are_structured(self):
        message = intent_router.resolve_fuzzy_intent("prepare a LinkedIn message to Alex saying hello")
        self.assertEqual(message["name"], "social_draft_message")
        self.assertEqual(message["arguments"], {
            "platform": "linkedin", "recipient": "alex", "content": "hello",
        })
        channel = intent_router.resolve_fuzzy_intent("search YouTube channels for Python")
        self.assertEqual(channel, {"name": "youtube_channel_search", "arguments": {"query": "python"}})
        settings = intent_router.resolve_fuzzy_intent("open Bluetooth settings")
        self.assertEqual(settings, {"name": "open_windows_settings", "arguments": {"page": "bluetooth"}})

    def test_social_drafts_and_windows_tools_are_structured(self):
        message = intent_router.resolve_fuzzy_intent("prepare a LinkedIn message to Alex saying hello")
        self.assertEqual(message["name"], "social_draft_message")
        self.assertEqual(message["arguments"], {
            "platform": "linkedin", "recipient": "alex", "content": "hello",
        })
        channel = intent_router.resolve_fuzzy_intent("search YouTube channels for Python")
        self.assertEqual(channel, {"name": "youtube_channel_search", "arguments": {"query": "python"}})
        settings = intent_router.resolve_fuzzy_intent("open Bluetooth settings")
        self.assertEqual(settings, {"name": "open_windows_settings", "arguments": {"page": "bluetooth"}})

    def test_youtube_music_and_media_follow_up_intents(self):
        examples = (
            ("play Atif Aslam songs", "youtube_search", {"query": "atif aslam songs", "play": True}),
            ("put on some Atif Aslam music", "youtube_search", {"query": "atif aslam", "play": True}),
            ("I want to listen to Atif Aslam", "youtube_search", {"query": "atif aslam", "play": True}),
            ("find Atif Aslam songs on YouTube", "youtube_search", {"query": "atif aslam songs", "play": False}),
            ("open an Atif Aslam playlist", "youtube_search", {"query": "atif aslam", "play": True}),
            ("search for React JS tutorials and play the first video", "youtube_search", {"query": "react js tutorials", "play": True}),
            ("find Python tutorials on YouTube", "youtube_search", {"query": "python tutorials", "play": False}),
            ("search Python tutorials and play the first video", "youtube_search", {"query": "python tutorials", "play": True}),
            ("search for React tutorials", "youtube_search", {"query": "react tutorials", "play": False}),
            ("find videos about artificial intelligence", "youtube_search", {"query": "artificial intelligence", "play": False}),
            ("play the latest song by Arijit Singh", "youtube_search", {"query": "latest arijit singh", "play": True}),
            ("find the newest video by React", "youtube_search", {"query": "newest react", "play": False}),
            ("play a playlist of Punjabi songs", "youtube_search", {"query": "punjabi songs playlist", "play": True}),
            ("find the song Kesariya", "youtube_search", {"query": "kesariya", "play": False}),
            ("find a playlist of Punjabi songs", "youtube_search", {"query": "punjabi songs playlist", "play": False}),
            ("search Google for Next.js documentation", "browser_search", {"query": "next.js documentation", "site": "google"}),
            ("find the best free Python courses", "browser_search", {"query": "the best free python courses", "site": "google"}),
            ("open the first video", "browser_open_result", {"index": 1, "play": False}),
            ("play the second video", "browser_open_result", {"index": 2, "play": True}),
            ("what website is open", "browser_active_page", {}),
            ("refresh the page", "browser_refresh", {}),
            ("open Mr Beast video", "youtube_search", {"query": "mr beast", "play": True}),
            ("play song of Arjit Singh", "youtube_search", {"query": "Arijit Singh", "play": True}),
            ("play a song by Arijit Singh", "youtube_search", {"query": "arijit singh", "play": True}),
            ("play another one", "route_supported_command", {"command": "play another song"}),
            ("now play Arijit Singh", "youtube_search", {"query": "arijit singh", "play": True}),
            ("pause it", "route_supported_command", {"command": "pause video"}),
            ("continue", "route_supported_command", {"command": "resume playback"}),
        )
        for phrase, name, arguments in examples:
            with self.subTest(phrase=phrase):
                result = intent_router.resolve_fuzzy_intent(phrase)
                self.assertIsNotNone(result, phrase)
                self.assertEqual(result["name"], name, phrase)
                self.assertEqual(result["arguments"], arguments, phrase)
                self.assertTrue(intent_router.tool_registry.contains(name), phrase)

    def test_youtube_media_control_parameters(self):
        examples = (
            ("skip 10 seconds", "youtube_seek", {"seconds": 10}),
            ("go back 10 seconds", "youtube_seek", {"seconds": -10}),
            ("set playback speed to 1.5x", "youtube_set_playback_speed", {"speed": 1.5}),
            ("set playback speed to normal", "youtube_set_playback_speed", {"speed": 1.0}),
            ("make it full screen", "route_supported_command", {"command": "make the video full screen"}),
            ("play the next song", "youtube_media_action", {"action": "next"}),
        )
        for phrase, name, arguments in examples:
            with self.subTest(phrase=phrase):
                result = intent_router.resolve_fuzzy_intent(phrase)
                self.assertIsNotNone(result, phrase)
                self.assertEqual(result["name"], name, phrase)
                self.assertEqual(result["arguments"], arguments, phrase)

    def test_advanced_voice_control_phrases_route_to_supported_tools(self):
        examples = (
            ("mute the YouTube video", "youtube_media_action", {"action": "volume_mute"}),
            ("unmute the video", "youtube_media_action", {"action": "volume_unmute"}),
            ("open Reddit", "route_supported_command", {"command": "open reddit"}),
            ("open TikTok", "route_supported_command", {"command": "open tiktok"}),
            ("reopen the closed tab", "route_supported_command", {"command": "reopen closed tab"}),
            ("zoom in", "route_supported_command", {"command": "zoom in"}),
            ("find Python on this page", "route_supported_command", {"command": "find on page python"}),
            ("write a comment saying this is a great tutorial", "browser_fill_element",
             {"description": "comment", "text": "this is a great tutorial"}),
            ("unfollow this profile", "browser_click_element", {"description": "Unfollow"}),
            ("continue with Google", "browser_click_element", {"description": "Continue with Google"}),
            ("open my subscriptions", "browser_click_element", {"description": "Subscriptions"}),
            ("open that video", "browser_open_result", {"index": 1, "play": False}),
            ("play the first recommended video", "browser_open_result", {"index": 1, "play": True}),
            ("open Mr Beast video", "youtube_search", {"query": "mr beast", "play": True}),
            ("open Vishal Mishra song", "youtube_search", {"query": "vishal mishra songs", "play": True}),
        )
        for phrase, name, arguments in examples:
            with self.subTest(phrase=phrase):
                result = intent_router.resolve_fuzzy_intent(phrase)
                self.assertIsNotNone(result, phrase)
                self.assertEqual(result["name"], name, phrase)
                self.assertEqual(result["arguments"], arguments, phrase)

    def test_required_mishearing_and_control_aliases(self):
        cases = (
            ("open that view", "browser_open_result", {"index": 1, "play": False}),
            ("pause the view", "route_supported_command", {"command": "pause video"}),
            ("switch the tab", "route_supported_command", {"command": "next browser tab"}),
            ("unmute the speaker", "route_supported_command", {"command": "unmute sound"}),
            ("mute or unmute the speaker", "route_supported_command", {"command": "toggle mute"}),
        )
        for phrase, name, arguments in cases:
            with self.subTest(phrase=phrase):
                self.assertEqual(intent_router.resolve_fuzzy_intent(phrase), {
                    "name": name, "arguments": arguments,
                })

    def test_conversational_framing_preserves_supported_intents(self):
        examples = (
            ("Open YouTube.", "browser_open_url", {"url": "https://www.youtube.com"}),
            ("Hey, open YouTube.", "browser_open_url", {"url": "https://www.youtube.com"}),
            ("Can you please open YouTube?", "browser_open_url", {"url": "https://www.youtube.com"}),
            ("Please launch YouTube.", "browser_open_url", {"url": "https://www.youtube.com"}),
            ("Take me to YouTube.", "browser_open_url", {"url": "https://www.youtube.com"}),
            ("Could you start YouTube for me?", "browser_open_url", {"url": "https://www.youtube.com"}),
            ("Turn up the volume, please.", "increase_volume", {"amount": 10}),
            ("I cannot hear properly.", "increase_volume", {"amount": 10}),
            ("Can you go to the D drive?", "route_supported_command", {"command": "open drive d"}),
            ("Open the video titled Kesariya Official Video", "youtube_search", {"query": "kesariya official video", "play": True}),
            ("Open Arjit Sing song", "youtube_search", {"query": "Arijit Singh songs", "play": True}),
            ("Open Atif Aslam song", "youtube_search", {"query": "atif aslam songs", "play": True}),
            ("Open Ducky Bhai video", "youtube_search", {"query": "ducky bhai", "play": True}),
            ("Pause it.", "route_supported_command", {"command": "pause video"}),
            ("Resume playing.", "youtube_media_action", {"action": "resume"}),
        )
        for phrase, name, arguments in examples:
            with self.subTest(phrase=phrase):
                result = intent_router.resolve_fuzzy_intent(phrase)
                self.assertIsNotNone(result, phrase)
                self.assertEqual(result["name"], name, phrase)
                self.assertEqual(result["arguments"], arguments, phrase)

    def test_dynamic_parameters_are_validated(self):
        with self.assertRaises(intent_router.ValidationError):
            intent_router.tool_registry.invoke("set_volume", {"percent": 101})
        with self.assertRaises(intent_router.ValidationError):
            intent_router.tool_registry.invoke("route_supported_command", {"command": " " * 301})
        with self.assertRaises(ValueError):
            intent_router.tool_registry.invoke("run_python", {"code": "print('no')"})
        with self.assertRaises(intent_router.ValidationError):
            intent_router.tool_registry.invoke(
                "browser_click_element",
                {"description": "send message", "confirmed": True},
            )

    def test_gemini_declarations_only_expose_registered_tools(self):
        declarations = intent_router.tool_registry.gemini_declarations()
        names = {declaration["name"] for declaration in declarations}
        self.assertTrue({
            "route_supported_command", "set_volume", "increase_volume", "decrease_volume",
            "set_brightness", "increase_brightness", "decrease_brightness",
            "open_application", "create_folder", "take_screenshot", "ask_for_clarification",
            "browser_open_url", "browser_search", "youtube_search", "browser_inspect_page",
            "browser_click_element", "browser_type_text", "browser_scroll", "youtube_seek",
            "youtube_set_playback_speed", "browser_fill_element", "browser_open_result",
            "browser_active_page", "browser_list_tabs", "browser_refresh",
            "browser_screenshot", "browser_download_pdf",
        }.issubset(names))
        self.assertNotIn("set_wifi", names)
        self.assertNotIn("run_python", names)


if __name__ == "__main__":
    unittest.main()
