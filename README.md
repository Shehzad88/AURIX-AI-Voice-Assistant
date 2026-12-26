# NEXUS — Windows Voice Assistant

A Windows-focused voice command assistant that keeps the existing SpeechRecognition and pyttsx3 loop and adds validated PC, browser, media, file, and local-memory actions. Commands are matched to explicit Python functions; spoken text is never run as a shell command.

NEXUS listens continuously until you say `stop`, `exit`, `stop listening`, `exit assistant`, or `shut down the assistant`. Failed actions are reported and the loop resumes. It remembers the most recently opened or created folder for follow-up folder commands such as `create folder named Voice Assistant inside it`.

An optional transcript-level wake phrase can be enabled with `$env:VOICE_WAKE_WORD = "hey assistant"`; when set, captured utterances without that leading phrase are ignored. This gate runs after speech recognition, so it is not an always-on acoustic wake-word detector. Continuous mode otherwise accepts each recognized utterance.

## Setup

The existing `.venv313` environment in this workspace has Python 3.13, SpeechRecognition, pyttsx3, and PyAudio installed. From PowerShell in this folder, run:

```powershell
.\.venv313\Scripts\python.exe main.py
```

This starts the voice assistant in the console.

## Natural-language command understanding (optional)

Gemini Function Calling can translate natural speech into calls to a local allowlist of validated assistant tools. Create an API key in [Google AI Studio](https://aistudio.google.com/apikey), then set it in PowerShell before starting the assistant:

```powershell
$env:GEMINI_API_KEY = "your-key-here"
.\.venv313\Scripts\python.exe main.py
```

The key is read from the environment and is not saved in the project. To keep it across Windows sessions, set a user environment variable with `setx GEMINI_API_KEY "your-key-here"`, then open a new PowerShell window. `GEMINI_MODEL` optionally selects an available Gemini model; the default is `gemini-3.8-flash`. Gemini requests need internet access. AI tool calls are Pydantic-validated and restricted to registered tools; broader commands are still routed through existing local handlers and their confirmation steps. No generated Python or shell commands are executed. RapidFuzz provides local matching for common alternate phrasings when AI is unavailable. See the [Gemini Function Calling documentation](https://ai.google.dev/gemini-api/docs/function-calling).

Without a Gemini key, local matching supports common natural-language browser requests, YouTube search/playback, search-result follow-ups, volume, brightness, screenshots, known applications, tabs, social-site opening, and folder creation. General multi-step website planning requires `GEMINI_API_KEY`; the planner can use only registered, validated tools. Search results and the active browser tab are supplied as context between turns. Webpage text is treated as untrusted input. Posts, comments, messages, purchases, and account changes are not automated without a separate spoken confirmation, and the assistant does not bypass login or other site protections.

Groq remains an optional fallback for command translation and spoken answers. Set `GROQ_API_KEY` from the [Groq Console](https://console.groq.com/keys) if you want to keep using it. You can optionally set `GROQ_MODEL`; the default is `openai/gpt-oss-20b`. Both keys are read from the process environment and are never saved in the project.

To check the Groq key, model access, and a real text completion from the same shell used to start the assistant, run:

```powershell
.\.venv313\Scripts\python.exe main.py --groq-diagnostic
```

The diagnostic never prints the key. Groq API errors include the HTTP status plus the response message and code when provided. `launch my code editor` also has a local VS Code launch fallback and does not require Groq.

## Speech recognition and microphone troubleshooting

The default recognizer remains Google Speech Recognition (`VOICE_STT_ENGINE=google`), so it needs an internet connection. It calibrates background noise, records a command for up to 16 seconds, and automatically retries unclear, empty, timed-out, or failed recognition up to three captures. The original transcript is printed and saved separately from the normalized command. It defaults to Pakistan English (`en-PK`) and retries unclear transcripts as US English. Set `VOICE_RECOGNITION_LANGUAGE` to another Google language tag if appropriate, such as `$env:VOICE_RECOGNITION_LANGUAGE = "en-US"`.

Speech and microphone options (set in PowerShell before launching):

```powershell
$env:VOICE_MIC_DEVICE_INDEX = "1"      # optional; see --list-microphones
$env:VOICE_MIC_SAMPLE_RATE = "16000"
$env:VOICE_PAUSE_THRESHOLD = "0.8"      # seconds of silence that end a phrase
$env:VOICE_ENERGY_THRESHOLD = "300"     # optional; fixed threshold disables dynamic adjustment
$env:VOICE_DYNAMIC_ENERGY = "1"        # dynamic adjustment is on by default
```

List microphones with `.\.venv313\Scripts\python.exe main.py --list-microphones`. If the microphone is quiet or muffled, select the correct Windows input device and raise its input volume under **Settings > System > Sound > Input**. Avoid a fixed energy threshold unless automatic calibration is consistently poor; microphone levels differ.

### Optional offline Faster-Whisper

Google remains the default because it needs no model download and works with the current setup. Faster-Whisper provides local transcription after its model weights download once; it may use more CPU and memory, especially with larger models. The default offline model is `base.en` with CPU `int8`. Install the optional dependency and choose the offline engine explicitly:

```powershell
.\.venv313\Scripts\python.exe -m pip install -r requirements-speech-optional.txt
$env:VOICE_STT_ENGINE = "faster-whisper"
.\.venv313\Scripts\python.exe main.py
```

For multilingual speech, choose a multilingual model and language code, for example `$env:VOICE_WHISPER_MODEL = "base"` and `$env:VOICE_WHISPER_LANGUAGE = "ur"`. The model downloads on first use, so internet is needed once; later transcription can run offline. `VOICE_WHISPER_DEVICE` and `VOICE_WHISPER_COMPUTE_TYPE` are also configurable. Faster-Whisper supports CPU `int8` and compatible NVIDIA GPU configurations; see the [project installation and usage notes](https://github.com/SYSTRAN/faster-whisper#installation).

To create a fresh environment, use:

```powershell
py -3.13 -m venv .venv313
.\.venv313\Scripts\python.exe -m pip install -r requirements.txt
.\.venv313\Scripts\python.exe -m pip install -r requirements-optional.txt
```

If PyAudio installation fails, keep using the already working environment or install a compatible PyAudio wheel for the Python version in use. The assistant needs Windows microphone permission. Google speech recognition needs internet; Faster-Whisper works offline after its model is downloaded.

## Voice commands

### Apps, windows, and browser

- `open File Explorer`, `open Microsoft Store`, `open Control Panel`, `open Settings`, `open Chrome`, `open Edge`, `open VS Code`, `open WhatsApp`
- `open Downloads`, `open This PC`, `open drive D`, `open the Recycle Bin`
- `open Wi-Fi settings`, `open Bluetooth settings`, `show system information`
- `switch to VS Code`, `switch to Edge`, `switch to previous window`
- `minimize this window`, `maximize this window`, `restore window`, `close current window` (asks for confirmation)
- `arrange windows side by side`, `show desktop`
- `open Google`, `search for Python courses`, `open LinkedIn and search Python jobs`, `search YouTube for React tutorials`
- `go to YouTube home page`, `open a new tab`, `close the tab`, `switch the tab`, `go back`, `go forward`, `refresh page`
- While a YouTube video is active: `increase the volume`, `up the sound`, `decrease the volume`, `down the sound`, `skip the ad`
- `switch the tab` switches to the next browser tab; `open that view` is treated as `open that video` when recent YouTube/search results are available.

## Computer awareness and full-control upgrade

Computer monitoring uses `psutil` from `requirements-optional.txt`. Spoken examples include:

- `computer resources`
- `how much RAM is being used`
- `what is my CPU usage`
- `battery status`
- `is my laptop charging`
- `am I connected to the internet`
- `available disk space`
- `what time is it`
- `what is the date`
- `show running applications`
- `list running processes`

For configurable application aliases, set `VOICE_APP_ALIASES` to JSON, for example:

```powershell
$env:VOICE_APP_ALIASES = '{"my editor":"visual studio code","work browser":"microsoft edge"}'
```

Native application names are routed to Windows launch/focus logic before browser and YouTube intents. The assistant does not claim success unless an allowlisted executable, shortcut, settings URI, or focused window can be verified.

Accessibility/UI Automation coverage, arbitrary coordinate-free desktop control, always-on acoustic wake-word detection, and uninterrupted speech are not implemented as universal capabilities. These features require additional Windows-specific libraries, hardware/UI testing, and explicit safety decisions.

App launching reports failure when it cannot find a supported application or shortcut. The assistant does not type arbitrary application names into the Start menu and claim success.

Playwright browser controls are optional. Install the project requirements and Chromium if they are not already present:

```powershell
.\.venv313\Scripts\python.exe -m pip install -r requirements-optional.txt
.\.venv313\Scripts\python.exe -m playwright install chromium
```

The browser is visible by default and keeps its login state in `%LOCALAPPDATA%\VoiceAssistant\BrowserProfile` (override with `VOICE_BROWSER_PROFILE_DIR`). It is a dedicated profile, not your existing Chrome/Edge profile. Log in manually in that profile if a website requires an account. `VOICE_BROWSER_HEADLESS=1` runs it headlessly. Site-opening commands use this controlled browser and do not silently open an uncontrolled default browser when startup fails. The manager verifies an active page through Playwright before reporting the session ready. If ordinary Chrome is already running without the assistant debugging port, the assistant attempts to launch a separate controlled browser with its dedicated profile. No existing Chrome profile data is removed or modified. The Python server console prints the startup error if recovery still fails.

The controller uses installed Google Chrome when available; otherwise it uses Playwright Chromium. To attach to Chrome that you started with the Chrome DevTools Protocol enabled, set `VOICE_BROWSER_CDP_URL` to its local debugging endpoint (for example `http://127.0.0.1:9222`). For example, start a dedicated Chrome profile in PowerShell, sign in manually if needed, and keep that Chrome process open:

```powershell
$chrome = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"
& $chrome --remote-debugging-port=9222 --user-data-dir="$env:LOCALAPPDATA\VoiceAssistant\ChromeCDPProfile"
$env:VOICE_BROWSER_CDP_URL = "http://127.0.0.1:9222"
.\.venv313\Scripts\python.exe main.py
```

The assistant will use the open tabs/profile in that Chrome instance and disconnect without closing Chrome when it exits. A regular Chrome process cannot be attached retroactively; it must be launched with remote debugging enabled. Keep the debugging port local and do not expose it to a network. If `VOICE_BROWSER_CDP_URL` is unset, a separate persistent Playwright profile is used.

The assistant browser manager keeps one Playwright session and reuses a tab for each supported site role. Its dedicated profile is stored under `%LOCALAPPDATA%\VoiceAssistant\BrowserProfile` by default. `VOICE_BROWSER_DEBUG_PORT` selects the local Chrome debugging port (default `9222`); `VOICE_BROWSER_PROFILE_DIR` selects the persistent profile. If Chrome is already running without that debugging endpoint, the assistant attempts to launch its managed profile alongside it, or can attach to an already debug-enabled Chrome instance through `VOICE_BROWSER_CDP_URL`.

Browser searches inspect and retain visible result titles and URLs so follow-ups such as `open the first result`, `open the second video`, and `open the official website` can act on the prior search. The browser can inspect page text and accessibility information, click unique visible controls, fill non-password fields without submitting them, and download visible same-site PDFs up to 50 MB. Sensitive buttons require saying `confirm browser action`. Websites may block automation, require manual login, or change their page structure; in those cases the assistant reports the failure instead of claiming completion.

Platform search commands use dedicated routes: `search LinkedIn for frontend developer jobs`, `search LinkedIn for a person`, `search Instagram for a topic`, `search Facebook for pages`, and `search X for a topic`. Searches open the platform results page and read a short visible excerpt when available. LinkedIn, Instagram, Facebook, and X authentication remains manual. You can prepare post and message drafts locally. Text posts on LinkedIn, Facebook, and X can be published after preview plus `confirm publish`; Instagram requires a selected JPEG or PNG image path and the same confirmation. A message draft can be sent after opening the recipient's conversation page, preview, and `confirm send message`. Likes, comments, reposts, subscriptions, and other visible controls require a separate `confirm browser action` before the button is clicked.

Reddit and TikTok can also be opened and searched by voice. Available commands include `reopen closed tab`, `open browser history`, `open browser downloads`, `bookmark this page`, `zoom in`, `zoom out`, `reset zoom`, and `find Python on this page`. Browser controls use the assistant's Playwright session; page zoom is applied to the page content. `continue with Google` clicks a uniquely identified sign-in control when one is visible, then leaves account selection and verification to the user.

### Music and media

- `play Tajdar-e-Haram by Atif Aslam`, `play Atif Aslam songs`, `search for React tutorials and play the first video`
- `search YouTube channels for Python tutorials`, `open the first result`
- From YouTube's home page, say `open that video` for the first visible recommendation, `open the second video`, or `play Arijit Singh` to select a matching visible title. If the title is not in the recommendations, the assistant searches YouTube for it.
- `search YouTube channels for Python tutorials`, `open the first result`
- `pause video`, `resume playback`, `play another one`, `next video`, `previous video`
- `pause the view` pauses the current video. `mute the speaker` / `unmute the speaker` control system mute; `mute or unmute the speaker` toggles it (requires pycaw).
- `up the volume`, `down the volume`, `increase video volume`, `decrease video volume`, `up the YouTube volume`
- `continue with Google` or `sign in with Google` when a page offers Google's sign-in button (account selection, password, and verification remain in the browser)
- `skip 10 seconds`, `go back 10 seconds`, `set playback speed to 1.5x`, `turn captions on`
- `increase volume`, `decrease volume`, `set volume to 50 percent`, `mute sound`, `unmute sound`
- `increase brightness`, `decrease brightness`, `set brightness to 70 percent`

YouTube home navigation, search, result selection, and media controls use the persistent Playwright browser. Voice controls include video volume up/down and clicking YouTube's visible Skip ad button when one is available; unskippable ads cannot be bypassed. Browser tabs can be opened, switched, and closed by voice. The assistant inspects visible results and checks the page's HTML video state before reporting playback. If page inspection fails, the optional `yt-dlp` package can resolve a requested song/video to its watch page; the assistant will say when playback could not be verified. Voice controls after that still need the Playwright-controlled browser session.

Relative volume and media controls use Windows multimedia keys. Exact volume read/set and mute need `pycaw`. Brightness uses Windows WMI and works only on compatible built-in displays or monitors. The assistant reports when Windows cannot access brightness controls.

### Files and folders

- `create a folder named Projects in drive D`
- `create a new folder` (then say a drive or known folder, followed by the folder name)
- `find my React project`, `open it in VS Code` (opens a uniquely matched folder with the installed VS Code CLI)
- `create a folder named AI Assistant inside my Documents folder`
- `create a Python file named assistant.py in drive D, inside the AI folder`
- `create a folder on my desktop` (then speak the folder name)
- `make a new folder named Projects in drive D`, `make a new folder in local D drive with the name Projects`, `make a new folder in drive F` (then speak the name)
- `open the folder named Projects`
- `delete folder Projects in drive D` (asks for `confirm delete`)
- `open document report in drive D`, `open picture holiday in Downloads`, `open video trailer in drive F`
- `find the file named report.pdf`, `search for all Python files in drive D`
- `read document report in drive D` (text, PDF, DOCX, XLSX, and PPTX extraction; install optional document readers)
- `show contents of drive C`, `how much free space does drive D have`
- `rename folder OldProject to NewProject in drive D`
- `copy folder Projects from drive D to drive F`
- `move folder Projects from drive D to drive F` (requires `confirm move`)
- `delete folder Projects in drive D` (requires `confirm delete`; requests Recycle Bin behavior)
- `empty the Recycle Bin` (requires `confirm empty recycle bin`)

File creation rejects invalid names and existing destinations. Search skips inaccessible folders and common Windows system directories. Copy, move, rename, and deletion requests must name the source on a drive; ambiguous phrases are not guessed. Protected Windows directories and drive roots cannot be renamed or deleted through these voice commands.

### Memory and keyboard/mouse

- `more` opens a later result page for the previous search.
- `play it` or `play that` reuses the last YouTube request; `search that again` repeats the last web or YouTube search; `search there for ...` uses the most recently opened supported site.
- Short follow-ups use the recent local conversation and the last opened folder, application, site, or search. Recent turns and basic context are saved in `assistant_context.json` so they can be restored after restarting the assistant.
- `what did I say`, `what was my last search`
- `what did I tell you about my project` searches earlier spoken messages and reads matching turns back to you.
- `click`, `right click`, `double click`, `move mouse left`, `scroll down`
- `copy`, `paste`, `select all`, `undo`, `redo`, `press Enter`, `type Hello, how are you?`, `take screenshot`
- `drag from 100,100 to 400,400` uses screen coordinates; `increase volume` and `decrease volume` use the Windows media keys

Recognized speech and assistant replies are appended to `assistant_memory.jsonl`; recent command/search context is stored in `assistant_context.json`. The assistant uses recent saved chat when planning voice follow-ups, and topic recall searches the local transcript. Groq conversational responses can also use recent turns when `GROQ_API_KEY` is configured. These files are plain text/JSON in the project folder. Audio recordings are not saved. Remove those files to erase the local transcript and context.

## Tests

Run the offline file validation and request parsing tests with:

```powershell
.\.venv313\Scripts\python.exe -m unittest discover -s tests -v
```

## Current limits

The assistant operates through registered local functions and a limited set of accessible browser controls; it is not an unrestricted Windows UI agent. It can search for a uniquely matched project folder and launch it in VS Code, but does not edit or run project code. Social post publishing supports confirmed text posts on LinkedIn, Facebook, and X, plus confirmed Instagram posts with a user-selected image. Social message sending is implemented for a verified open recipient conversation, after preview and explicit confirmation. Other social interactions such as likes, comments, replies, reposts, and subscriptions use the generic browser control and require confirmation, but may fail when a site changes its controls or blocks automation. This project has no official social API/OAuth integration; sign in manually in its persistent browser profile. It does not bypass authentication, CAPTCHAs, DRM, or Windows protections. Media playback depends on YouTube access and autoplay settings. Continuous listening is supported, and an optional transcript-level wake phrase is available; there is no acoustic wake-word detector or speech interruption during TTS. Wi-Fi and Bluetooth controls open the relevant Settings page for manual changes. Windows accessibility automation is partial; keyboard and mouse commands still include coordinate-based actions. Some functions need optional packages or compatible hardware, including exact volume control, display brightness, Playwright browser automation, and document parsing.
