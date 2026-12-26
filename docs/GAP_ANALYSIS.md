# Feature Gap Analysis

| Feature | Exists | File/function | Action |
|---|---|---|---|
| Persistent browser context / reuse | Partial | `browser_agent.BrowserAgent._ensure_context` | fix: role-tab reuse and configurable debug port — implemented |
| Single Chrome manager | Partial | `main.browser_controller`, `BrowserManager` | fix: manager, role tabs, existing debug-session reuse — implemented |
| Exact/local/fuzzy routing | Yes | `main.handle_command`, `intent_router.resolve_fuzzy_intent` | skip code changes; regression tests passed |
| Gemini registered-tool calls | Partial | `main.gemini_interpret_intent`, `ToolRegistry` | fix: confidence/schema validation audit only where missing |
| Groq fallback | Partial | `main.ai_interpret_command` | skip unless code gap found |
| Conversational context | Partial | `ConversationContext`, `resolve_contextual_command` | fix/add required voice aliases — implemented |
| Multi-step commands | Partial | `main.handle_command` sequence splitter | fix comma/then splitting and report thrown step errors — implemented |
| YouTube search, result selection, playback | Partial | `BrowserAgent`, `intent_router`, `main` tools | add only missing phrases/features |
| Windows app/window/file/volume/brightness controls | Partial | `main.py`, `system_controls.py`, `file_manager.py`, `WindowManager` | skip existing; add missing safety/config features |
| Chrome tab/navigation/page controls | Partial | `BrowserAgent` | skip existing; add missing routines |
| Social platforms, search, drafts, publishing | Partial | `social_media/controller.py`, `main.py` | skip existing; add missing operations only if safe |
| Structured history and deletion | Partial | JSONL `main.recent_chat_history`, `ui.history_page` | add SQLite-compatible history UI/store migration |
| Settings persistence | No | environment settings only in `ui.settings_page` | add `settings.json` and UI controls |
| Tasks persistence | Partial | `assistant_tasks.json` via `ui.tasks_page` | fix voice integration |
| Timers, reminders, routines | No | none | add later |
| System monitoring | Partial | `system_controls.get_system_info` | add optional psutil details |
| Incognito and memory controls | No | JSONL memory helpers | add later |
| Shared confirmation policy | Partial | per-command flows, `PermissionManager` | fix common helper/config level |
| Offline automated tests | Yes, partial | `tests/` unittest suite | add regression coverage for new behavior |

## Existing design preserved

The current command handler and registered tools remain the compatibility layer. No working feature is replaced merely to make it fit the new module plan. Browser and operating-system actions will continue through existing modules where possible.
