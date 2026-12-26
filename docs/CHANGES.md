# Change Log

## Browser and routing increment

### Implemented
- Added `browser_manager.py` with a single process-wide `BrowserManager` instance used by the existing `main.browser_controller` integration.
- Reuses one tab per supported site role and focuses the existing tab when a service is reopened.
- Reuses an already debug-enabled local Chrome at `VOICE_BROWSER_DEBUG_PORT`; otherwise launches the existing dedicated persistent profile with that port. When a normal Chrome process is detected without debugging, reports that it must be closed before managed launch.
- Added aliases for `open that view`, `pause the view`, `switch the tab`, speaker mute/unmute phrases, and system mute toggle.
- Added `system_controls.get_muted()` and the toggle handler.
- Expanded multi-step splitting to support comma-separated steps and reports exceptions with the step number.
- Added regression tests for role-tab reuse and required aliases.

### Modified / added files
- Added `browser_manager.py`, `docs/GAP_ANALYSIS.md`, `docs/DECISIONS.md`, `docs/CHANGES.md`.
- Modified `main.py`, `browser_agent.py`, `intent_router.py`, `system_controls.py`, `README.md`, `tests/test_browser_agent.py`, and `tests/test_intent_router.py`.

### Configuration
- `VOICE_BROWSER_DEBUG_PORT` (default `9222`), `VOICE_BROWSER_PROFILE_DIR`, and existing `VOICE_BROWSER_CDP_URL` are used for managed Chrome.
- No new package is required.

### Known limitations / deferred work
- Chrome detection and CDP recovery need a real Windows run to verify across Chrome versions. A normal running Chrome is not forcibly terminated; the user must close it.
- Existing YouTube, Windows, browser, and social handlers are retained. Unsupported operations in the requested broad feature list remain unimplemented; see `GAP_ANALYSIS.md`.
- UI history/settings persistence, timers/reminders, routines, SQLite migration, full shared confirmation settings, and advanced integrations remain pending.
- This directory has no Git metadata, so commits cannot be created in this environment.

## Verification
- `.venv313\Scripts\python.exe -m unittest discover -s tests -v`: 89 tests passed.
- The app was not launched. `pytest` is not installed in `.venv313`; the existing unittest suite was run instead.
