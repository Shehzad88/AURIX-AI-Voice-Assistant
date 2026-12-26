# Voice Assistant Implementation Status

## Existing architecture inspected

The existing project is retained and extended rather than replaced. `main.py` remains the runtime/integration entry point; `intent_router.py` validates model-produced function calls and local intent matches; `file_manager.py` owns path-checked file operations; `browser_agent.py` owns a persistent Playwright session; and focused modules now own conversation context, document extraction, Windows windows, permission classification, wake phrase filtering, and platform-specific social navigation.

## Phase completion

| Phase | Status | Implemented scope |
|---|---|---|
| 1. Inspect and plan | Complete | Existing architecture, dependencies, safety boundaries, and baseline behavior documented. |
| 2. Intent and context | Complete for registered functions | Gemini/Groq optional translation, local fuzzy routing, typed arguments, bounded conversation history, active browser/search/result context, clarifications, and bounded multi-command sequencing. AI services require their own environment key. |
| 3. Windows PC and files | Core allowlisted actions complete | App/window controls, supported keyboard/mouse actions, drives, safe file/folder operations, missing-location prompts, document reading, system info/settings, volume/brightness where supported, and verification. Wi-Fi/Bluetooth changes are handed off to Settings. UI Automation selectors are not yet comprehensive. |
| 4. Browser and YouTube | Implemented; live environment dependent | Persistent Playwright, page inspection, search/result references, YouTube video/channel search, playback/media controls, tab restore, page zoom, browser history/download/bookmark shortcuts, in-page search, and stale-result checks. Site layout, login, autoplay, network, and browser installation affect live behavior. |
| 5. Social media | Partial, guarded flows | Platform navigation/search adapters for Facebook, Instagram, LinkedIn, X, Reddit, and TikTok; preview and confirmation for LinkedIn/Facebook/X text posts, Instagram image posts, and messages in a verified open conversation. Other likes/comments/replies/reposts/subscriptions use guarded generic controls where uniquely accessible; no official API/OAuth integration is included. |
| 6. Tool integration | Complete for implemented actions | Registered schemas use validated arguments and allowlisted local handlers. No model-generated shell/code execution. |
| 7. Security and verification | Core safeguards implemented | Risk classification, explicit confirmations for sensitive browser controls and external posts/messages, path validation, cancellation of pending destructive actions, and post-action checks in supported operations. |
| 8. Tests and docs | Offline tests complete | 86 unit tests pass, including mocked YouTube query fallback, home recommendation title matching and follow-up selection, browser restore/shortcuts/zoom, YouTube voice routing, intent routing, file, conversation, voice, and social flows. Live device/account/network checks require the user's configured Windows session. |

## Setup

Start the assistant in the configured environment:

```powershell
.\.venv313\Scripts\python.exe main.py
```

Install optional document, browser, and hardware integrations as needed:

```powershell
.\.venv313\Scripts\python.exe -m pip install -r requirements-optional.txt
.\.venv313\Scripts\python.exe -m playwright install chromium
```

Install `requirements-speech-optional.txt` only to use offline Faster-Whisper. Set `GEMINI_API_KEY` or `GROQ_API_KEY` in the process environment to enable those services; local matching still works without them. Speech can use Google online recognition by default or Faster-Whisper after its model is installed. The optional `VOICE_WAKE_WORD` is a transcript filter, not acoustic wake-word detection.

Run the offline regression suite:

```powershell
.\.venv313\Scripts\python.exe -m unittest discover -s tests -v
```

## Required user setup and remaining scope

- For model-based natural-language planning, provide a Gemini or Groq API key in a local environment variable. Do not paste keys into chat or commit them.
- For social actions, sign into each desired service manually in the assistant's persistent browser profile. This project has no OAuth/API app credentials. Instagram publishing additionally needs a local JPEG/PNG image path. Message sending needs the recipient's conversation open and verifiable on the site.
- For actual YouTube/browser behavior, install Playwright Chromium or configure a supported Chrome CDP session, ensure internet access, and sign in manually if required.
- Windows capabilities vary: brightness depends on display hardware; precise master volume depends on `pycaw`; Wi-Fi/Bluetooth are changed manually in Settings. D:/other drives must exist and be accessible.
- The requested always-on acoustic wake-word engine, interruption of active speech, full accessibility/UI Automation coverage, robust platform-specific interactions for every social operation, official social OAuth/API flows, and full extraction of the large `main.py` integration hub are not implemented. Completing those requires selected wake-word/speech services, Windows hardware/UI testing, and platform policy/credential decisions.

Do not describe a live action as successful unless the controlled app/site returns a verification signal. Authentication, CAPTCHA, rate limits, UAC, and platform restrictions remain manual boundaries.

## Full-control upgrade audit (2026-12-19)

### Findings

- `main.py` is the integration hub and contains both deterministic routing and large numbers of commands. Native app routing can be intercepted by browser/social routing if an app name is not dispatched early enough.
- Existing native app launching, window focusing, keyboard shortcuts, mouse helpers, file operations, system volume, settings navigation, and Playwright browser controls are substantive and should be preserved.
- Browser automation depends on a persistent Playwright/Chrome session and live CDP/profile availability. Active-page detection must not be assumed to equal the visually focused PC Chrome tab.
- Full accessibility/UI Automation and arbitrary desktop control are not present. Coordinates and fixed keyboard shortcuts are acceptable as bounded fallbacks, not as a claim of complete UI control.
- Computer awareness is incomplete: RAM/system basics exist, but CPU, disk, battery, network, running application summaries, and reliable focused-app reporting need a dedicated module.

### Upgrade implementation sequence

1. Extract computer-awareness reporting into a dedicated module and add deterministic voice queries.
2. Add verified native app/window/controller helpers while keeping `main.py` as the compatibility entry point.
3. Tighten app-name aliases and route native app commands before browser intents.
4. Harden Playwright target activation and YouTube control error reporting.
5. Add safety confirmation policies for sensitive actions and tests for routing/argument validation.
6. Document remaining live Windows/browser/manual-test boundaries.

This upgrade is intentionally modular and bounded: it does not execute model-generated shell/code, arbitrary processes, or unverified UI actions.
