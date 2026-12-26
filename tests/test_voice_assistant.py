import os
import tempfile
import unittest
import io
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
import urllib.error
from unittest.mock import Mock, call, patch

import main
import file_manager


class FakeMicrophone:
    def __enter__(self):
        return object()

    def __exit__(self, *_args):
        return False


class FakeRecognizer:
    def __init__(self, results):
        self.results = iter(results)
        self.capture_count = 0
        self.recognition_calls = 0

    def adjust_for_ambient_noise(self, _source, duration):
        self.calibration_duration = duration

    def listen(self, _source, timeout, phrase_time_limit):
        self.capture_count += 1
        self.timeout = timeout
        self.phrase_time_limit = phrase_time_limit
        return object()

    def recognize_google(self, _audio, language):
        self.recognition_calls += 1
        result = next(self.results)
        if isinstance(result, Exception):
            raise result
        return result


class SpeechAssistantTests(unittest.TestCase):
    def test_youtube_voice_search_fallback_opens_resolved_video_when_page_inspection_fails(self):
        downloader = Mock()
        downloader.__enter__ = Mock(return_value=downloader)
        downloader.__exit__ = Mock(return_value=False)
        downloader.extract_info.return_value = {
            "entries": [{"id": "video1234", "title": "Arijit Singh song"}],
        }
        fake_ytdlp = ModuleType("yt_dlp")
        fake_ytdlp.YoutubeDL = Mock(return_value=downloader)
        previous_browser = main.browser_controller
        try:
            main.browser_controller = SimpleNamespace(has_active_page=lambda: False)
            with patch.dict(sys.modules, {"yt_dlp": fake_ytdlp}), \
                 patch.object(main, "open_url", return_value=True) as open_url:
                result = main._fallback_youtube_search("Arijit Singh songs", play=True)
            self.assertEqual(result["title"], "Arijit Singh song")
            self.assertFalse(result["playing"])
            open_url.assert_called_once_with("https://www.youtube.com/watch?v=video1234")
        finally:
            main.browser_controller = previous_browser

    def test_transcript_normalization_and_aliases(self):
        examples = {
            "Could you launch my code edit, please?": "launch my code editor",
            "open file explore.": "open file explorer",
            "open my browser": "open browser",
            "open file explorer window": "open file explorer",
            "open microsoft edge window": "open microsoft edge",
            "open control panel window": "open control panel",
            "increase the volume": "increase volume",
            "turn the sound up a little": "increase volume",
            "increase the brightness": "increase brightness",
            "turn the brightness up": "increase brightness",
            "decrease the brightness": "decrease brightness",
            "large the screen": "make the video full screen",
            "minimize the screen": "exit fullscreen",
            "find and play a song by Atif Aslam": "play atif aslam",
        }
        for spoken, expected in examples.items():
            with self.subTest(spoken=spoken):
                self.assertEqual(main.normalize_transcript(spoken), expected)

    def test_listen_retries_unclear_speech_and_returns_one_command(self):
        unknown = main.sr.UnknownValueError()
        fake = FakeRecognizer([unknown, unknown, unknown, unknown, "Could you launch my code edit?"])
        with patch.dict("os.environ", {"VOICE_RECOGNITION_LANGUAGE": "en-US", "VOICE_STT_ENGINE": "google"}), \
             patch.object(main, "speak") as speak, patch.object(main, "record_memory"):
            result = main.listen(microphone_factory=FakeMicrophone, recognizer_instance=fake)
        self.assertEqual(result, "launch my code editor")
        self.assertEqual(fake.capture_count, 3)
        self.assertEqual(speak.call_count, 2)
        self.assertEqual(main.last_raw_transcript, "Could you launch my code edit?")

    def test_failed_speech_returns_empty_after_three_captures(self):
        unknown = main.sr.UnknownValueError()
        fake = FakeRecognizer([unknown] * 6)
        with patch.dict("os.environ", {"VOICE_RECOGNITION_LANGUAGE": "en-US", "VOICE_STT_ENGINE": "google"}), \
             patch.object(main, "speak") as speak:
            result = main.listen(microphone_factory=FakeMicrophone, recognizer_instance=fake)
        self.assertEqual(result, "")
        self.assertEqual(fake.capture_count, 3)
        self.assertEqual(speak.call_count, 3)

    def test_ambiguous_delete_does_not_dispatch(self):
        self.assertEqual(file_manager.parse_file_request("delete folder Projects"), {
            "action": "prompt_delete_drive", "name": "projects",
        })
        old_pending = main.pending_delete_name
        main.pending_delete_name = None
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
             patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
             patch.object(main, "speak"), patch.object(main, "groq_api_key", return_value=""), \
             patch.object(main.file_manager, "send_to_recycle_bin") as execute:
            main.handle_command("delete folder Projects", allow_ai=False)
        execute.assert_not_called()
        self.assertEqual(main.pending_delete_name, "projects")
        main.pending_delete_name = old_pending

    def test_delete_request_still_waits_for_confirmation(self):
        original_pending = main.pending_file_action
        main.pending_file_action = None
        try:
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "speak"), patch.object(main.file_manager, "send_to_recycle_bin") as delete_file:
                main.handle_command("delete folder Projects in drive D", allow_ai=False)
                delete_file.assert_not_called()
                self.assertEqual(main.pending_file_action["action"], "delete_path")
        finally:
            main.pending_file_action = original_pending

    def test_unrelated_command_cancels_pending_delete_before_it_can_be_confirmed(self):
        previous_action = main.pending_file_action
        try:
            main.pending_file_action = {"action": "delete_path", "name": "Projects", "drive": "D"}
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "speak"), \
                 patch.object(main.file_manager, "send_to_recycle_bin") as delete_path:
                main.handle_command("open chrome", allow_ai=False)
                self.assertIsNone(main.pending_file_action)
                main.handle_command("confirm delete", allow_ai=False)
                delete_path.assert_not_called()
        finally:
            main.pending_file_action = previous_action

    def test_groq_error_body_is_reported_without_key(self):
        secret = "test-key-never-print"
        body = json.dumps({"error": {
            "message": "Model is blocked for this project.",
            "code": "model_permission_blocked_project",
        }}).encode()
        http_error = urllib.error.HTTPError("https://api.groq.com", 403, "Forbidden", {}, io.BytesIO(body))
        with patch.dict("os.environ", {"GROQ_API_KEY": secret}), \
             patch.object(main.urllib.request, "urlopen", side_effect=http_error):
            with self.assertRaises(main.GroqAPIError) as caught:
                main.groq_request("/chat/completions", {"model": "example"})
        self.assertEqual(caught.exception.status, 403)
        self.assertEqual(caught.exception.code, "model_permission_blocked_project")
        self.assertIn("Model is blocked for this project", str(caught.exception))
        self.assertNotIn(secret, str(caught.exception))

    def test_gemini_function_call_invokes_only_registered_tool(self):
        body = json.dumps({"candidates": [{
            "content": {"parts": [{
                "functionCall": {
                    "name": "increase_volume",
                    "args": {"amount": 20},
                },
            }]},
        }]}).encode()
        final_body = json.dumps({"candidates": [{
            "content": {"parts": [{"text": "Done."}]},
        }]}).encode()
        previous_tool = main.last_intent_tool
        try:
            with patch.dict("os.environ", {"GEMINI_API_KEY": "test-gemini-key"}), \
                 patch.object(
                     main.urllib.request, "urlopen",
                     side_effect=[io.BytesIO(body), io.BytesIO(final_body)],
                 ), \
                 patch.object(main, "speak"), \
                 patch.object(main.intent_router.tool_registry, "invoke", return_value=True) as invoke:
                self.assertTrue(main.gemini_interpret_intent("make it louder"))
            invoke.assert_called_once_with("increase_volume", {"amount": 20})
            self.assertEqual(main.last_intent_tool, "increase_volume")
        finally:
            main.last_intent_tool = previous_tool

    def test_gemini_rejects_invalid_tool_arguments_before_execution(self):
        body = json.dumps({"candidates": [{
            "content": {"parts": [{
                "functionCall": {
                    "name": "set_volume",
                    "args": {"percent": 120},
                },
            }]},
        }]}).encode()
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-gemini-key"}), \
             patch.object(main.urllib.request, "urlopen", return_value=io.BytesIO(body)):
            self.assertIsNone(main.gemini_interpret_intent("set volume to 120"))
        with self.assertRaises(main.intent_router.ValidationError):
            main.intent_router.tool_registry.invoke("set_volume", {"percent": 120})

    def test_local_intent_changes_volume_by_requested_percentage(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
             patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
             patch.object(main, "speak"), \
             patch.object(main, "gemini_api_key", return_value=""), \
             patch.object(main, "groq_api_key", return_value=""), \
             patch.object(main.system_controls, "get_volume", return_value=40), \
             patch.object(main.system_controls, "set_volume", return_value=60) as set_volume:
            main.handle_command("increase sound by 20%", allow_ai=True)
        set_volume.assert_called_once_with(60)

    def test_exact_volume_command_uses_the_registered_tool(self):
        with patch.object(main, "speak"), \
             patch.object(main.system_controls, "get_volume", return_value=45), \
             patch.object(main.system_controls, "set_volume", return_value=55) as set_volume:
            main.handle_command("increase volume", allow_ai=False)
        set_volume.assert_called_once_with(55)

    def test_native_app_commands_do_not_use_the_controlled_browser(self):
        for command in ("open file explorer", "open microsoft edge", "open control panel"):
            with self.subTest(command=command), \
                 patch.object(main, "open_app", return_value=True) as open_app, \
                 patch.object(main, "speak"):
                main.handle_command(command, allow_ai=False)
            open_app.assert_called_once_with(
                "file explorer" if command == "open file explorer"
                else "microsoft edge" if command == "open microsoft edge"
                else "control panel"
            )

    def test_volume_commands_target_youtube_when_youtube_is_active(self):
        browser = Mock()
        browser.current_url = "https://www.youtube.com/watch?v=example"
        browser.media_action.return_value = {
            "volume_percent": 50,
            "changed": True,
            "muted": False,
        }
        with patch.object(main, "browser_controller", browser), patch.object(main, "speak"):
            main.handle_command("increase volume", allow_ai=False)
        browser.media_action.assert_called_once_with("volume_up")

    def test_invalid_exact_volume_does_not_change_system_volume(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
             patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
             patch.object(main, "speak"), \
             patch.object(main.system_controls, "set_volume") as set_volume:
            main.handle_command("set volume to 120", allow_ai=False)
        set_volume.assert_not_called()

    def test_open_app_focuses_existing_window_before_launching_another(self):
        with patch.object(main, "focus_window", return_value=True) as focus, \
             patch.object(main.subprocess, "Popen") as popen:
            self.assertTrue(main.open_app("notepad"))
        focus.assert_called_once_with("notepad")
        popen.assert_not_called()

    def test_open_chrome_uses_the_controlled_persistent_browser(self):
        browser = SimpleNamespace(active_page_info=Mock(return_value={
            "title": "New Tab", "url": "about:blank", "tab_index": 1, "tab_count": 1,
        }))
        with patch.object(main, "browser_controller", browser), \
             patch.object(main, "focus_window") as focus:
            self.assertTrue(main.open_app("chrome"))
        browser.active_page_info.assert_called_once_with()
        focus.assert_not_called()

    def test_voice_command_opens_youtube_url(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
             patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
             patch.object(main, "open_url", return_value=True) as open_url, \
             patch.object(main, "speak"):
            main.handle_command("open youtube", allow_ai=False)
        open_url.assert_called_once_with("https://www.youtube.com")

    def test_first_video_on_youtube_home_can_be_opened_by_follow_up_voice_command(self):
        browser = SimpleNamespace(
            current_url="https://www.youtube.com/",
            search_context=None,
            capture_youtube_home_results=Mock(),
            open_search_result=Mock(return_value={
                "title": "Recommended video", "url": "https://www.youtube.com/watch?v=home1234",
            }),
        )
        browser.capture_youtube_home_results.side_effect = lambda: setattr(
            browser, "search_context", {
                "site": "youtube", "query": "YouTube home page videos", "kind": "home",
                "source_url": browser.current_url,
                "results": [{"title": "Recommended video", "url": "https://www.youtube.com/watch?v=home1234"}],
            },
        ) or {"results": browser.search_context["results"]}
        previous_browser = main.browser_controller
        previous_selected = main.conversation_context.selected_item
        try:
            main.browser_controller = browser
            with patch.object(main, "speak"):
                result = main._tool_browser_open_result({"index": 1, "play": False})
            self.assertEqual(result["title"], "Recommended video")
            browser.capture_youtube_home_results.assert_called_once_with()
            browser.open_search_result.assert_called_once_with(0)
        finally:
            main.browser_controller = previous_browser
            main.conversation_context.selected_item = previous_selected

    def test_named_home_page_video_uses_home_recommendations_before_searching(self):
        browser = SimpleNamespace(
            current_url="https://www.youtube.com/",
            open_youtube_home_video=Mock(return_value={
                "title": "Arijit Singh New Song", "playing": True,
                "results": [{"title": "Arijit Singh New Song", "url": "https://www.youtube.com/watch?v=home5678"}],
            }),
            search_youtube=Mock(),
        )
        previous_browser = main.browser_controller
        previous_search = main.last_search
        previous_page = main.search_page
        previous_context = main.conversation_context.active_search
        previous_site = main.conversation_context.active_site
        previous_selected = main.conversation_context.selected_item
        try:
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "browser_controller", browser), \
                 patch.object(main, "speak"):
                result = main._tool_youtube_search({"query": "Arijit Singh", "play": True})
            self.assertEqual(result["title"], "Arijit Singh New Song")
            browser.open_youtube_home_video.assert_called_once_with("Arijit Singh", play=True)
            browser.search_youtube.assert_not_called()
        finally:
            main.browser_controller = previous_browser
            main.last_search = previous_search
            main.search_page = previous_page
            main.conversation_context.active_search = previous_context
            main.conversation_context.active_site = previous_site
            main.conversation_context.selected_item = previous_selected

    def test_exact_requested_youtube_music_workflow_uses_browser_tools(self):
        browser = SimpleNamespace(
            media_context={"query": "atif aslam songs"},
            search_context={"site": "youtube", "query": "react tutorials", "results": [{"title": "React Tutorial"}]},
            has_active_page=lambda: True,
            current_url="https://www.youtube.com/watch?v=example",
            search_youtube=Mock(
                side_effect=lambda query, play=False: {
                    "query": query, "results": [], "title": query.title(), "playing": play,
                },
            ),
            open_search_result=Mock(return_value={
                "index": 1, "title": "React Tutorial", "url": "https://youtube.com/watch?v=example",
            }),
            play_youtube_result=Mock(return_value={
                "title": "React Tutorial", "url": "https://youtube.com/watch?v=example",
                "playing": True, "current_time": 1,
            }),
            media_action=Mock(
                side_effect=lambda action, value=None: {
                    "action": action,
                    "title": "Atif Aslam song",
                    "current_time": 10,
                    "playback_rate": value or 1.0,
                    "paused": action == "pause",
                },
            ),
        )
        previous_search = main.last_search
        try:
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "browser_controller", browser), \
                 patch.object(main, "open_url", return_value=True), \
                 patch.object(main, "speak"):
                workflow = (
                    "hey, open youtube",
                    "open Atif Aslam",
                    "search for Arijit Singh",
                    "play the first video",
                    "open Mr Beast video",
                    "play song of Arjit Singh",
                    "search for React tutorials",
                    "open the first video",
                    "play Atif Aslam songs",
                    "play another one",
                    "pause",
                    "resume",
                    "skip 10 seconds",
                    "set playback speed to 1.5x",
                    "now play Arijit Singh songs",
                )
                for phrase in workflow:
                    self.assertTrue(main.handle_command(phrase, allow_ai=False), phrase)
            self.assertEqual(
                [call.args[0] for call in browser.search_youtube.call_args_list],
                ["atif aslam", "arijit singh", "mr beast", "Arijit Singh", "react tutorials", "atif aslam songs", "arijit singh"],
            )
            browser.play_youtube_result.assert_called_once_with(0)
            browser.open_search_result.assert_called_once_with(0)
            self.assertIn(call("next"), browser.media_action.call_args_list)
            self.assertIn(call("pause"), browser.media_action.call_args_list)
            self.assertIn(call("resume"), browser.media_action.call_args_list)
            self.assertIn(call("skip", value=10), browser.media_action.call_args_list)
            self.assertIn(call("speed", value=1.5), browser.media_action.call_args_list)
        finally:
            main.last_search = previous_search

    def test_google_results_can_be_opened_in_follow_up_command(self):
        browser = SimpleNamespace(
            search_context={
                "site": "google",
                "query": "next.js docs",
                "results": [{"title": "Next.js Documentation", "url": "https://nextjs.org/docs"}],
            },
            search_web=Mock(return_value={
                "site": "google",
                "query": "next.js docs",
                "title": "Google Search",
                "url": "https://www.google.com/search?q=next.js",
                "results": [{"title": "Next.js Documentation", "url": "https://nextjs.org/docs"}],
            }),
            open_search_result=Mock(return_value={
                "index": 1,
                "title": "Next.js Documentation",
                "url": "https://nextjs.org/docs",
            }),
        )
        previous_search = main.last_search
        try:
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "browser_controller", browser), \
                 patch.object(main, "speak"):
                self.assertTrue(main.handle_command("search Google for Next.js documentation", allow_ai=False))
                self.assertTrue(main.handle_command("open the first result", allow_ai=False))
            browser.search_web.assert_called_once_with("next.js documentation", site="google")
            browser.open_search_result.assert_called_once_with(0)
        finally:
            main.last_search = previous_search

    def test_sensitive_browser_click_requires_a_separate_confirmation(self):
        browser = SimpleNamespace(
            click_element=Mock(side_effect=[
                main.browser_agent.BrowserConfirmationRequired("Sensitive action."),
                {"name": "Send message", "url": "https://example.com", "navigated": False},
            ]),
        )
        previous_pending = main.pending_browser_click
        try:
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "browser_controller", browser), \
                 patch.object(main, "speak"):
                self.assertTrue(main.handle_command("click Send message", allow_ai=False))
                self.assertEqual(main.pending_browser_click, "send message")
                browser.click_element.assert_called_once_with("send message", confirmed=False)
                self.assertTrue(main.handle_command("confirm browser action", allow_ai=False))
            self.assertEqual(
                browser.click_element.call_args,
                call("send message", confirmed=True),
            )
        finally:
            main.pending_browser_click = previous_pending

    def test_failed_intent_does_not_signal_assistant_to_exit(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
             patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
             patch.object(main, "speak"), \
             patch.object(main, "gemini_api_key", return_value=""), \
             patch.object(main, "groq_api_key", return_value=""), \
             patch.object(main, "open_app", return_value=False):
            self.assertTrue(main.handle_command("open chrome", allow_ai=False))

    def test_create_folder_followup_uses_remembered_directory(self):
        previous_directory = main.current_directory_context
        try:
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "speak"):
                main.current_directory_context = temp
                self.assertTrue(main._tool_create_folder({
                    "name": "Child",
                    "location": "current",
                }))
                self.assertTrue(os.path.isdir(os.path.join(temp, "Child")))
                self.assertEqual(main.current_directory_context, os.path.join(temp, "Child"))
        finally:
            main.current_directory_context = previous_directory

    def test_drive_folder_prompt_preserves_pending_drive_for_followup(self):
        previous_drive = main.pending_folder_drive
        try:
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "speak"), \
                 patch.object(main.file_manager, "create_folder", return_value=Path(temp) / "Projects") as create_folder:
                main.pending_folder_drive = None
                main.handle_command("create folder on drive D", allow_ai=False)
                self.assertEqual(main.pending_folder_drive, "D")
                main.handle_command("Projects", allow_ai=False)
                create_folder.assert_called_once_with("", "projects", drive="D")
                self.assertIsNone(main.pending_folder_drive)
        finally:
            main.pending_folder_drive = previous_drive

    def test_missing_folder_location_prompts_then_collects_drive_and_name(self):
        old_prompt = main.pending_new_folder_location
        old_drive = main.pending_folder_drive
        try:
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "speak"), \
                 patch.object(main.file_manager, "create_folder", return_value=Path(temp) / "Career Projects") as create_folder:
                main.pending_new_folder_location = False
                main.pending_folder_drive = None
                main.handle_command("create a new folder", allow_ai=False)
                self.assertTrue(main.pending_new_folder_location)
                main.handle_command("D drive", allow_ai=False)
                self.assertEqual(main.pending_folder_drive, "D")
                main.handle_command("Career Projects", allow_ai=False)
                create_folder.assert_called_once_with("", "career projects", drive="D")
                self.assertIsNone(main.pending_folder_drive)
        finally:
            main.pending_new_folder_location = old_prompt
            main.pending_folder_drive = old_drive

    def test_named_folder_without_location_asks_before_creating(self):
        old_name = main.pending_folder_name
        old_prompt = main.pending_new_folder_location
        old_directory = main.current_directory_context
        try:
            main.pending_folder_name = None
            main.pending_new_folder_location = False
            main.current_directory_context = None
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "speak"), \
                 patch.object(main.file_manager, "create_folder", return_value=Path(temp) / "Projects") as create_folder:
                result = main._tool_create_folder({"name": "Projects", "location": None})
                self.assertEqual(result["status"], "needs_clarification")
                create_folder.assert_not_called()
                main.handle_command("D drive", allow_ai=False)
                create_folder.assert_called_once_with("", "Projects", drive="D")
        finally:
            main.pending_folder_name = old_name
            main.pending_new_folder_location = old_prompt
            main.current_directory_context = old_directory

    def test_continuous_loop_recovers_from_action_exception_until_stop(self):
        with patch.object(main, "speak"), \
             patch.object(main, "listen", side_effect=["first command", "stop listening"]) as listen, \
             patch.object(main, "handle_command", side_effect=[RuntimeError("test failure"), False]) as handle, \
             patch("builtins.print"):
            self.assertTrue(main.run_assistant())
        self.assertEqual(listen.call_count, 2)
        self.assertEqual(handle.call_count, 2)

    def test_polite_code_editor_command_uses_existing_local_handler(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
             patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
             patch.object(main, "speak"), patch.object(main, "open_app", return_value=True) as open_app:
            main.handle_command("Could you launch my code editor, please?", allow_ai=False)
        open_app.assert_called_once_with("code editor")

    def test_find_project_then_open_selected_folder_in_vscode(self):
        previous_selection = main.conversation_context.selected_item
        previous_directory = main.current_directory_context
        previous_results = list(main.project_search_results)
        try:
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "speak"), \
                 patch.object(main, "user_folder", side_effect=[temp, None, None]), \
                 patch.object(main.file_manager, "available_drives", return_value=[]), \
                 patch.object(main.file_manager, "find_directories", return_value=[Path(temp)]), \
                 patch.object(main.shutil, "which", return_value="code.exe"), \
                 patch.object(main.subprocess, "Popen") as popen:
                main.handle_command("Find my React project", allow_ai=False)
                self.assertEqual(main.conversation_context.selected_item.get("type"), "project")
                main.handle_command("Open it in VS Code", allow_ai=False)
            popen.assert_called_once_with(["code.exe", str(Path(temp).resolve())])
        finally:
            main.conversation_context.selected_item = previous_selection
            main.current_directory_context = previous_directory
            main.project_search_results = previous_results

    def test_linkedin_jobs_follow_up_uses_active_platform(self):
        class Browser:
            current_url = "https://www.linkedin.com/"
            search_context = None
            media_context = None

            def open_url(self, url):
                self.current_url = url
                return {"url": url, "title": "LinkedIn"}

            def inspect_current_page(self, max_chars=500):
                return {"text": "Frontend Engineer jobs", "title": "Search"}

        class Social:
            def __init__(self):
                self.calls = []

            def search(self, platform, query, category="all"):
                self.calls.append((platform, query, category))
                return {"url": "https://www.linkedin.com/search/results/jobs/", "title": "Jobs"}

        previous_browser = main.browser_controller
        previous_social = main.social_controller
        try:
            browser = Browser()
            social = Social()
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "browser_controller", browser), \
                 patch.object(main, "social_controller", social), \
                 patch.object(main, "speak"):
                main.conversation_context.active_site = None
                main.handle_command("open LinkedIn", allow_ai=False)
                main.handle_command("Search for frontend developer jobs", allow_ai=False)
            self.assertEqual(social.calls, [("linkedin", "frontend developer jobs", "jobs")])
        finally:
            main.browser_controller = previous_browser
            main.social_controller = previous_social

    def test_linkedin_post_is_previewed_and_requires_confirmation(self):
        class Browser:
            def __init__(self):
                self.submissions = []

            def submit_social_text_post(self, platform, text):
                self.submissions.append((platform, text))
                return {"platform": platform, "text": text, "verified": True}

        previous_social = main.social_controller
        previous_selection = main.conversation_context.selected_item
        previous_pending = main.pending_social_publish
        try:
            browser = Browser()
            main.social_controller = main.SocialMediaController(browser)
            main.pending_social_publish = None
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "speak"):
                main.handle_command("Write a LinkedIn post about my new project and then publish it", allow_ai=False)
                self.assertIsNotNone(main.social_controller.get_post_draft("linkedin"))
                self.assertEqual(browser.submissions, [])
                self.assertEqual(main.pending_social_publish, "linkedin")
                main.handle_command("confirm publish", allow_ai=False)
            self.assertEqual(len(browser.submissions), 1)
            self.assertIsNone(main.social_controller.get_post_draft("linkedin"))
        finally:
            main.social_controller = previous_social
            main.conversation_context.selected_item = previous_selection
            main.pending_social_publish = previous_pending

    def test_social_message_command_creates_local_unsent_draft(self):
        previous_social = main.social_controller
        previous_selection = main.conversation_context.selected_item
        try:
            main.social_controller = main.SocialMediaController(object())
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "speak"):
                main.handle_command("Prepare a LinkedIn message to Alex saying Hello there", allow_ai=False)
                draft = main.social_controller.get_message_draft("linkedin")
            self.assertEqual(draft["recipient"], "alex")
            self.assertEqual(draft["text"], "hello there")
            self.assertEqual(main.conversation_context.selected_item["type"], "social_message_draft")
        finally:
            main.social_controller = previous_social
            main.conversation_context.selected_item = previous_selection

    def test_message_send_requires_confirmation_and_verifies_result(self):
        class Browser:
            def __init__(self):
                self.sent = []

            def submit_social_message(self, platform, recipient, text):
                self.sent.append((platform, recipient, text))
                return {"platform": platform, "recipient": recipient, "text": text, "verified": True}

        previous_social = main.social_controller
        previous_selection = main.conversation_context.selected_item
        previous_pending = main.pending_social_send
        try:
            browser = Browser()
            main.social_controller = main.SocialMediaController(browser)
            main.social_controller.save_message_draft("linkedin", "Alex", "Hello there")
            main.conversation_context.selected_item = {"type": "social_message_draft", "platform": "linkedin"}
            main.pending_social_send = None
            with tempfile.TemporaryDirectory() as temp, \
                 patch.object(main, "MEMORY_FILE", temp + "/memory.jsonl"), \
                 patch.object(main, "CONTEXT_FILE", temp + "/context.json"), \
                 patch.object(main, "speak"):
                main.handle_command("send it", allow_ai=False)
                self.assertEqual(browser.sent, [])
                main.handle_command("confirm send message", allow_ai=False)
            self.assertEqual(browser.sent, [("linkedin", "Alex", "Hello there")])
        finally:
            main.social_controller = previous_social
            main.conversation_context.selected_item = previous_selection
            main.pending_social_send = previous_pending


if __name__ == "__main__":
    unittest.main()
