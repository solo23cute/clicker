# Clicker

A free AI buddy for Windows. It sees your screen, talks with you, drives your PC,
searches the web, helps you code, makes pictures and 3D models, builds whole
games with levels, remembers what matters, and runs tasks on a schedule. It is
built like a small Jarvis, with a desktop pet beside your mouse and Skydive-style
live progress and annotations on screen.

Clicker brings together the common features of open-source Clicky replacements
(OpenClicky, Clacky, clicky-desktop), open-source Jarvis assistants and OpenAI
Skydive's ideas. Every Clicker feature is free with no subscription, no paywall
and no paid tier. Clicker works with no key by default: **Clicker Free** gives
free online chat with no key, and **Ollama on this PC** gives unlimited free
chat and PC tools with no key and no internet. Clicker Free tries more than one
free online service when one is busy; each service has its own limits. Voice
input, the wake word and dictation also work offline on Windows with built-in
Windows Speech and no key. You can also sign in to a
**ChatGPT account** through Codex or a **Google Gemini account** through the
official Antigravity CLI with **AI Accounts**, or pick **Freebuff AI**
(free key, plain chat), **ChatGPT / OpenAI** (paid key), **Claude / Anthropic**
(paid key), **DeepSeek** (paid key), **Google Gemini** (free key, vision and
voice input), **OpenRouter**, or **Any AI** (any OpenAI-compatible API address,
model and key) in Settings. Web search, weather,
images, 3D, games and voices need no key.

## Download, QR codes and GitHub

- **GitHub repository:** <https://github.com/solo23cute/clicker> (its own public repo).
- **Download page with QR codes:** <https://solo23cute.github.io/clicker/>
- **Android APK (direct download):** <https://github.com/solo23cute/clicker/raw/main/downloads/Clicker.apk>
  Scan `qr_android_apk.png` (also `docs/qr-android.png` and `dist/qr_android_apk.png`)
  with an Android phone camera to download it directly.
- **GitHub Releases (APK and Windows EXE):** <https://github.com/solo23cute/clicker/releases/latest>
  Download the latest `Clicker.apk` for Android or `Clicker.exe` for Windows.
- **iPhone and iPad:** Scan `qr_ios_install.png` (`docs/qr-ios.png`) with an iPhone
  or iPad camera. It opens the Clicker iPhone page in Safari: tap **Share** >
  **Add to Home Screen**, then paste your PC phone link once. There is no App
  Store download because unsigned native iPhone apps cannot be installed without
  an Apple Developer account. In the Clicker desktop window, **Show phone link
  and code** now shows two QR codes: one for iPhone/iPad/Android web app and one
  for the Android APK.
- **Mac:** Download the source from GitHub and run `run_mac.command` (see
  [MAC.md](MAC.md)). The Mac launcher chats with AI, serves the phone page, and
  makes games and projects. Mouse and keyboard control of the computer is
  Windows only.
- **Printable local QR page:** `dist/clicker_download_qr.html` shows the Android
  and iPhone QR codes to scan from the PC screen. Rebuild the QR pages with
  `python make_downloads.py`.

## Skydive, HeyClicky and Freefall features (original re-engineering)

## Clicker 3.5.11: No key needed for chat or voice

- **No key is ever required.** Clicker Free is the default and needs no key. If a saved provider needs a key and has none, Clicker now switches to Clicker Free on its own instead of opening Settings to ask for a key.
- **Free online chat tries another service when one is busy.** Clicker Free tries Pollinations first, then free no-key services from Kilo AI Gateway and OVHcloud AI Endpoints. Each service has its own limits and can be busy; Clicker says so plainly when all are busy. The free online services are best for chat. For PC tools, use Ollama on this PC.
- **Free offline voice on Windows.** Talk, dictation, the wake word and real-time voice now work on Windows with built-in Windows Speech and no key or internet. If faster-whisper, Whisper CLI or a Google Gemini key is set, Clicker still uses that first; Windows Speech is the fallback. Accuracy is lower than Gemini or Whisper, so speak clearly and keep commands short.
- **Android standalone app.** Clicker Free in the Android app also tries the extra free no-key services when Pollinations is busy.
- **Checked on this PC:** selfcheck passed all checks, a live no-key chat reply worked, and Windows Speech turned a spoken test recording ("open notepad please") into text with no key. The APK was rebuilt and checked for manifest version and packaging; no Android phone was connected, so it was not installed or tested on a real phone.

## Clicker 3.5.10: Streamed speech plays once in order, and Mini orb check

- **Streamed speech now uses a queue.** The first sentence of a streamed reply starts once when it is ready. The rest of the reply waits until the current sentence finishes, then plays in order. Tool narration and the final reply also wait in the same queue. Stopping or cancelling clears the queue, so old speech does not repeat or cut off newer speech.
- **Windows speech playback no longer hangs or ignores Stop.** The Windows MCI audio commands must run on the same worker thread that opened the audio. Before, status and stop calls came from another thread and failed with MCI error 263, so the finished callback waited up to 60 seconds and Stop could not stop the audio. Playback checks now run on the owning thread, so the finished callback fires when audio ends and Stop works.
- **Checked on this PC:** The rebuilt EXE was run with a local streaming test server. A two-sentence reply made exactly two temp audio files, one after the other with no overlap, and no repeated playback. The real Jarvis window and Mini orb were also checked with screenshots: clicking **Mini** shrinks Jarvis to a 112x112 top-center orb, clicking the orb restores Jarvis, and right-clicking the orb starts Talk.
- **Builds:** `Clicker.apk` (version 3.5.10, versionCode 18) and `Clicker.exe` are rebuilt for this release. The APK was checked for manifest version and packaging; no Android phone was connected to this PC, so it was not installed on a real phone.

## Clicker 3.5.9: Clearer action controls and quick agents and suggestions on the PC panel

- **Action mode, action speed and safety gate are now plain Settings rows.** The full Settings window has separate labeled controls for **Action mode** (Drive, Guide, Dry-run, Background), **Action speed** (Deliberate, Balanced, Fast), and the **Safety gate** check box "Ask before risky actions (recommended)", each with a short note that says what it does. The Jarvis Settings panel on the PC now has the same three controls and saves them too.
- **Panel Home shows named agents and suggestions directly.** The PC panel Home page now has a **Named agents** box with **New agent**, **Ask**, **Remember** and **More** buttons, and a **Suggestions** box with **Do it**, **Adjust**, **Dismiss** and **Refresh** buttons. Select an item and click a button, or double-click an item to ask an agent or start a suggestion. The **Agents** and **Suggestions** tabs still have the full set of controls.
- **Builds:** `Clicker.apk` (version 3.5.9, versionCode 17) and `Clicker.exe` are rebuilt for this release. The APK was checked for manifest version and packaging; no Android phone was connected to this PC, so it was not installed on a real phone.

## Clicker 3.5.8: Fixes found while testing the built EXE

- **Gemini account chat now works with long prompts.** On a real Windows run, asking Clicker through the phone page failed with `[WinError 206] The filename or extension is too long` because the full instructions went on the command line. Clicker now sends the whole prompt to Antigravity CLI on standard input with stream-json, so long prompts work. Tested on this PC with a 40,000-character prompt.
- **Settings buttons stay on screen.** Settings was 1090 pixels tall, so on a 1080p screen the **AI Accounts**, **Save** and **Cancel** buttons were cut off below the screen. Settings now fits the screen height, the form scrolls with the mouse wheel, and the buttons stay at the bottom.
- **Gemini API model list leaves out audio and image models.** The key-based Gemini list showed TTS models as the phone and PC picks. Audio, image, embedding and other non-chat models are now filtered out.
- **AI Accounts stays in front of Settings.** While AI Accounts is open, Settings is no longer always-on-top, so Settings cannot cover the account buttons. Closing AI Accounts brings Settings back to the front.
- **Builds:** `Clicker.apk` (version 3.5.8, versionCode 16) and `Clicker.exe` are rebuilt for this release. The APK was checked for manifest version and packaging; no Android phone was connected to this PC, so it was not installed on a real phone.

## Clicker 3.5.7: ChatGPT and Google Gemini account sign-in with model switching

- **Sign in to both accounts and switch without signing out.** Clicker Settings now has an **AI Accounts** button (also Jarvis > AI Accounts & models, and phone Jarvis > AI model). **Sign in with ChatGPT** opens the official Codex CLI browser login; **Sign in with Google** opens the official Google Antigravity CLI (`agy`) browser login, or Gemini CLI if that is installed. The Google Gemini API key option is still there as a backup. Both sign-ins stay saved when you switch between them, and each provider keeps its own saved key, address and model.
- **Good models picked for phone and PC.** The panel reads models from the signed-in Codex and Antigravity accounts, marks a fast, good pick for the phone and a stronger pick for the PC, and has **Use phone pick** and **Use PC pick** buttons. On the phone page, Jarvis > AI model lets you switch the same ChatGPT or Gemini models for your PC and phone together. Switching updates both; it is not two separate settings. On this PC, the current picks were `gpt-6-luna` for ChatGPT and `gemini-helium-low` (phone) / `gemini-helium-high` (PC) for Gemini.
- **Tested here:** ChatGPT chat through Codex sign-in, Google Gemini chat through Antigravity CLI sign-in, switching ChatGPT to Gemini and back while keeping the previous provider's key, and both fake-CLI and phone-UI checks in `selfcheck.py`. The ChatGPT and Gemini account options are plain chat only (no screen tools); simple local PC actions still run locally. The Android app alone cannot use the PC's account sign-ins; connect it to the PC phone page, or use an API key on the phone alone.
- **Builds:** `Clicker.apk` (version 3.5.7, versionCode 15) and `Clicker.exe` are rebuilt for this release.

## Clicker 3.5.6: Background mode fixes for real Windows apps

- **Background mode now works on real Notepad and dialogs.** Tested on Windows 11 Notepad and its Save As dialog. Background click now adds the missing WindowsBase point type, finds inner controls inside WinUI apps and legacy Win32 dialogs, expands menus, invokes buttons and focuses text fields without moving the pointer. Standard Win32 buttons are clicked with a posted button message, so dialogs that open another dialog do not make Background mode report a false failure.
- **Background typing updates dialogs correctly.** Standard dialog edit boxes now receive select-all and typed characters through native control messages instead of a raw text set, so the Save As dialog actually saves under the new name. Notepad's editor still uses Windows accessibility. Tested: background click into Notepad, background text into Notepad, File > Save as, text into the filename box, Save and Cancel all worked with the mouse pointer left still.
- **Builds:** `Clicker.apk` (version 3.5.6, versionCode 14) and `Clicker.exe` are rebuilt for this release.

## Clicker 3.5.5: Jarvis for Windows, tiny top screen, instant games and phone control

- **Jarvis for Windows has its own full screen.** The new Jarvis window is a dark, arc-reactor Jarvis screen with its own header and controls. **Settings** opens a panel right inside the Jarvis screen, so provider, API key, model, API address, voice, Speak replies and Listen as I speak are all in one place. **Open full Settings** still opens the full Clicker Settings window when needed.
- **Mini Jarvis tiny top screen.** Click **Mini** in the Jarvis screen header (or the tray item **Mini Jarvis (tiny top screen)**) to shrink Jarvis into a small, round, always-on-top orb at the top center of the screen. Drag it to move it. Left-click it to bring the full Jarvis screen back. Right-click it to start or stop talk. It pulses and shows voice bars while Jarvis speaks. **Mini** in the full Jarvis screen hides it back to the orb, and the tray item also brings the full screen back.
- **Speaks as replies arrive.** Replies now stream text into the Jarvis screen while the model writes, and Jarvis starts speaking the first sentence right away while the rest is still being written. You can type or click Talk at any time to interrupt Jarvis and start listening or send a new question. The Jarvis screen also starts **Listen as I speak** (Live voice) on its own when a voice key or local Whisper is set up, so it listens while you talk and answers without extra clicks. Freebuff AI is plain text chat (its API ignores tools), so simple PC actions run locally instead of waiting on the model.
- **Fast games and commands without waiting for the AI.** Plain requests like "make me a game about cats", "play a game", "play my games" and "what can you do" now run instantly on the PC. Clicker builds the game with the built-in offline game maker and opens it right away, or opens your saved game, without a slow model round trip.
- **Lower voice wait.** The real-time voice mode now reacts sooner: shorter partial checks, shorter silence wait and a shorter minimum speech time, with early action for clear commands like open, click, type and call.
- **Mobile voice model and full PC control.** The phone Jarvis screen now has **Voice** and **Control PC** buttons. Voice opens the Jarvis voice settings with a voice model selector (the same voice list as the PC) and a Manage and preview voices button. Control PC opens one-tap PC actions such as screenshot, open Notepad, make a game, my games, lock PC and PC status, and you can still ask anything in the box because the phone page runs Jarvis on your PC (mouse, keyboard, apps, files, screenshots and games). The Android app now has its own **Voice model** panel for the phone voice, a **Connect PC** button, and its AI settings still let you change the AI model and AI key on the phone.
- **Builds:** `Clicker.apk` (version 3.5.5, versionCode 13) and `Clicker.exe` are rebuilt for this release.

## Clicker 3.5.4: Jarvis screen, talk-over voice and phone calls

- **Phone Jarvis screen opens by itself and is no longer blank.** It now shows the animated arc-reactor character on a canvas (same look as the PC Jarvis orb, with shape variants), spins and pulses in each state, and shows moving voice bars while Jarvis speaks. Tap the character to start or stop hands-free talk. Add `?chat=1` to the phone link to open the normal chat page instead.
- **Talk over Jarvis (barge-in) on phone and PC.** In hands-free mode on the phone, the microphone stays live while Jarvis thinks and speaks. Start talking and Jarvis stops at once, then sends what you said. On Android the app uses live speech recognition; on the phone browser it uses Chrome speech recognition when available. Say "stop" to stop Jarvis and keep listening. On the PC, the Jarvis screen now has a bigger multi-line box, the Send button shows Interrupt while Jarvis works, and Talk or typing over Jarvis interrupts the current task and starts listening or the new question. The existing Live voice mode still gives full talk-over voice on the PC.
- **Bigger typing box.** The phone Jarvis box is a multi-line textarea that grows as you type (Enter sends, Shift+Enter makes a new line). The PC Jarvis box is also multi-line now (Enter sends, Shift+Enter makes a new line).
- **Faster replies.** On the Android app, phone Jarvis speaks with the phone voice immediately instead of waiting for the PC voice download. In the phone browser, Jarvis starts the server voice but falls back to the browser voice after about 1 second if the server voice is slow or offline. Replies show as text at once.
- **Real phone calls from the Android app.** Ask Jarvis "call Mom", "call 555 123 4567" or "call me". Save your own number under Phone > My phone number. The first call asks Android for Phone and Contacts permission. If Phone permission is denied, the dialer opens with the number so you can tap Call. The existing Call Jarvis button still makes the free Wi-Fi voice call inside Clicker.
- **Builds:** `Clicker.apk` (version 3.5.4, versionCode 12) and `Clicker.exe` are rebuilt for this release.

## Clicker 3.5.3: Chrome extension

**Clicker for Chrome** is a free, original Manifest V3 extension in `chrome_extension/` (also zipped at `downloads/ClickerChromeExtension.zip`).

- **Send the current tab or selected text to Clicker.** Click the Clicker icon in Chrome. The popup shows the tab title, address, page word count and selected text preview. Click **Send tab to Clicker** to save the page text and selection for Clicker, **Send selected text** to send only the selection, or type a prompt and click **Ask Clicker** to start Clicker with the tab context. **Open panel** opens the Clicker Panel on the PC.
- **Control the browser page from Clicker.** A new `browser` tool with actions `status`, `tab`, `read_page`, `selection`, `tabs`, `open_url`, `click` (by selector or visible text), `fill` (by selector or field label/placeholder, optional Enter submit), `press_key`, `scroll`, `back`, `forward`, `reload`, `switch_tab`, `close_tab`, `find` and `select_text`. Ask Clicker things like "Read my current Chrome tab and summarize it", "Click the Sign in button" or "Fill the search box with Clicker and press enter".
- **Install:** open `chrome://extensions` in Chrome, turn on **Developer mode**, click **Load unpacked** and pick the `chrome_extension` folder (unzip the download first). Keep Clicker open on the PC; the extension connects to the local bridge at `http://127.0.0.1:32123` and polls about every 0.7 seconds. Chrome cannot load a packed `.crx` from a zip without the Web Store, and Chrome blocks extensions on `chrome://` pages, the Chrome Web Store and other extensions' pages.
- **Limits:** `press_key` sends page-level keyboard events, not browser shortcuts like Ctrl+L or Ctrl+T; use `open_url` or `switch_tab` for those. Some sites use custom controls or shadow DOM that Clicker may not find. The bridge sends no CORS allow header, so the extension uses its `127.0.0.1` host permission; normal web pages cannot call the bridge from a browser tab. The normal safety gate and confirmations still apply. The extension is not on the Chrome Web Store.

Clicker 3.5.2 adds original equivalents of the main features from OpenAI Skydive, HeyClicky (Pro and Max) and the open-source Freefall project. Clicker is independent and does not copy code, logos or cloud services from them.

- **Real-time voice mode (Skydive and Freefall style).** Turn it on in Settings with **Real-time voice mode (talk over Jarvis, say stop to stop)**, click **Live voice** in the Jarvis screen, or say **real-time voice** or **voice mode on**. Clicker keeps listening while it works and talks, so you can talk over it. Clear actions like **open notepad**, **click the Start button**, **type hello**, **scroll down**, **press enter** and **take a screenshot** start as soon as the same partial words are heard twice, before you finish speaking. If you keep talking, the rest of the sentence is queued and runs after the first part. A new command while Clicker is busy stops the old task and starts the new one. Say **stop**, **stop Clicker**, **cancel** or **abort** to stop the speech and the task at once. Say **voice mode off** or **stop listening** to turn the mode off. It uses the existing voice input (Gemini key or offline Whisper) and the existing screen, mouse, keyboard, file and app tools, with the same action modes, safety gate and Esc twice stop. A few words that match what Jarvis is saying are ignored so speaker echo does not start tasks. Limits: it is not live screen video; early start happens only for clear action starters and needs a steady partial transcript; speed depends on your voice input service or local Whisper; speaker echo on open speakers can delay a command, so headphones help. If your mic cannot be opened, Clicker says so.
- **Jarvis screen on Windows and on your phone.**

- **Jarvis screen on Windows and on your phone.** Open the Jarvis screen from the Clicker tray icon, the PC panel or your phone page. You see a big Jarvis orb that shows when Jarvis is ready, listening, thinking, working or speaking. Type or talk to Jarvis in the same screen. The screen loads your recent chat history. Buttons open Settings, named Agents, Suggestions, Phone link and Stop. On the phone, tap the big Jarvis button for the same screen with chat, Talk, Call Jarvis, Settings, Agents and Suggestions.
- **Settings on one page.** Clicker Settings has controls for Action mode (Drive, Guide, Dry-run, Background), Action speed (Deliberate, Balanced, Fast) and the safety gate (Ask before risky actions). Save applies them at once. On the phone, open Jarvis > Settings for the same three controls.
- **Agents and Suggestions in the PC panel and on the phone.** The PC panel has Agents and Suggestions tabs. Make, ask, remember for and open the folder of each named agent without typing commands. For suggestions, click Do it, Adjust, Dismiss, Refresh or Reset. The phone Jarvis screen has the same Agents and Suggestions buttons.

- **Action modes (Freefall-style).** Switch with the `computer_mode` tool or quick commands `guide mode`, `dry run`, `background mode`, `drive mode`.
  - **Drive:** normal Clicker mouse and keyboard control.
  - **Guide:** explains, points and draws on screen with `annotate_screen` and `show_numbers`, and refuses every click, type or change.
  - **Dry-run:** plans each action and reports the plan without acting.
  - **Background:** tries Windows accessibility actions for clicks and text so your real pointer stays still. Keys, scrolling and dragging need Drive mode. If Windows has no accessibility action for a control, Clicker says so plainly and does not move the pointer.
- **Action speed and model speed preference.** Say `action speed deliberate`, `balanced` or `fast` for click and typing speed. `model_speed` stores a Default or Fastest preference; real model speed depends on your AI provider and key.
- **Safety gate.** On by default. Clicker asks before sending mail, deleting files, running commands, opening payment or checkout pages, or typing or saving passwords, API keys and card details. Freefall and Skydive also confirm risky steps before they run.
- **Esc twice to stop.** While Clicker works, press Esc twice within one second to stop the task, like Freefall and Skydive.
- **On-screen answers and drawings.** Answer cards with steps, pointers, numbered controls, arrows, circles and notes already appear on screen in every mode.
- **Named agents (HeyClicky Clickys style).** Use `agents` to create named helpers such as a research agent or coding agent. Each one keeps its own instructions, role, memory, chat history and folder under your Clicker Projects/Agents folder. Save and recall facts, log chats and write files for each agent.
- **Proactive suggestions (HeyClicky style).** Use `suggestions` or say `suggestions` / `what should I do`. Clicker suggests things from today's schedule, reminders, unseen missed calls and recent notes. You can do, adjust or dismiss each one. Suggestions stay free with no limit.
- **MCP client and server.** Connect Clicker to other tools with MCP, and run Clicker itself as an MCP server for Claude Code, Codex or Cursor with `python -m clicker.mcp_server`. This matches Freefall's MCP server feature and HeyClicky custom MCP connections.
- **100+ app catalog and multiple accounts per app (HeyClicky Pro/Max style).** Use `accounts` action `apps` to see the catalog count and examples. Add as many accounts as you need, with labels like Work or Personal. Clicker opens the right sign-in page and keeps passwords encrypted on the PC. Gmail accounts can also be read and searched with an app password.
- **Voice, dictation, languages and routines.** Clicker already has voice chat, push-to-talk, wake words, anywhere dictation in the language you speak, 80+ voices, custom voices, routines, multiple workflows, missions and agent jobs that keep working in turns. Offline speech uses Whisper when installed.
- **Quick commands with no AI call.** `guide mode`, `dry run`, `background mode`, `drive mode`, `action speed fast`, `next tab`, `previous tab`, `new tab`, `close tab`, `refresh page`, `zoom in`, `zoom out`, `suggestions`, `set a timer for 10 minutes`, `play music lofi beats`, `pause music`, `next song`, `volume up` and `news`.
- **Honest limits.** Clicker does not stream live screen video like Skydive on macOS because Windows screen and microphone streaming need provider-specific live APIs. It does not include a Chrome browser extension, native macOS screen capture, Codex sign-in or paid provider limits from those apps. Background mode depends on each app exposing Windows accessibility actions. Clicker uses only the screenshot it takes for a task and has no telemetry.

## Jarvis Core (built from open-source Jarvis ideas)

Clicker 3.4.0 adds the main features found across open-source Jarvis assistants:

- **MCP tools (Model Context Protocol).** Add MCP servers from other AI and Jarvis projects with `mcp` action `add_server`. Clicker lists their tools, calls them and reads the text results. Server settings are saved in Clicker's folder. Only servers you add can run.
- **Local document knowledge base (RAG).** `knowledge` learns text files or pasted text, splits the search with a local TF-IDF ranker and returns matching passages with titles, sources and excerpts. It works offline with no extra package.
- **Timers and Pomodoro.** `timer` sets a timer (for example 10 minutes or 30 seconds), lists active timers with time left, cancels one, and starts a 25-minute Pomodoro. Quick commands like "set a timer for 10 minutes" and "start a pomodoro" also work without an AI call. Timers use Clicker's reminder scheduler and alert you with text and voice while Clicker is open.
- **News with sources.** `get_news` reads free Google News RSS feeds for top stories or any topic and category, with source, time and link. No key is needed. Use `open_webpage` to read a full story.
- **Music and media control.** `media` opens YouTube, Spotify or SoundCloud searches and controls play/pause, next, previous, mute and volume. Quick commands like "play music lofi hip hop", "pause music", "next song" and "volume up" work without an AI call.
- **Deep research reports.** `deep_research` runs several web searches, opens the best pages, saves a Markdown report with source links and source text in your Clicker Projects/Research folder, and returns the path.
- **Local Ollama control.** `local_ai` checks whether Ollama is running, lists installed and loaded models, recommends free models and pulls a model by name. Use it with Settings > Ollama for offline chat and PC tools with no key.
- **Offline speech-to-text.** Voice input and the wake word use Google Gemini when a key is set, then local Whisper if `faster-whisper` is installed (`pip install faster-whisper`) or the OpenAI Whisper command is in PATH, then built-in Windows Speech on Windows (no key, no internet). Pick a Whisper model with `local_stt_model` in config or `CLICKER_WHISPER_MODEL`, default `base`. Windows Speech accuracy is lower than Gemini or Whisper.
- **Open-source limits stay honest.** No app can install every feature from every Jarvis project automatically. MCP covers outside tools, plugins and skills cover saved workflows, and the limits on device status and missed calls are Android and network limits: a phone must open the Clicker page or app to report status, and Android requires Phone permission for the call log. Some phones block call logs in their system. Clicker says so plainly and never fakes those results.

## What Clicker can do

- **Talk with you.** Press `Ctrl + Alt + Space`. The bar opens next to the mouse.
  Type, or click **Talk** and speak. Follow-up questions keep the last 10 turns.
- **Welcome chat on first run.** Clicker talks with you like a friendly helper:
  it asks who you are and what your plans or projects are, saves the answers in
  memory, and uses your name and plans in later chats. It keeps voice replies on
  and turns on background listening when voice input is available (Windows Speech,
  Whisper or a Gemini key). Run it again any
  time with **Welcome tutorial** in Settings.
- **Background listening.** With the wake word on, say **Hey Clicker** or
  **Hey Jarvis**. Add the task in the same breath ("Hey Clicker, help me with my
  game") or just say the wake words and talk. Clicker pauses listening while it
  works, speaks or records, then listens again. It needs a Gemini key because
  speech is turned into text by Google. Hands-free mode keeps talking without
  the wake words.
- **Self-running missions.** Give Clicker a big goal, like "build a game and share
  it" or "organize my project folder and fix the errors". Clicker saves it as a
  mission and works on it round after round by itself, with all its tools. It
  keeps going until the goal is done, needs you (login, permission, payment), or
  you pause or stop it. Missions are saved, so an active mission starts again
  after Clicker restarts. Ask Clicker to list, pause, resume or stop missions.
  Missions still follow Clicker's safety checks, hard limits and your AI
  provider's limits.
- **Multiple workflows with status dots.** Keep several workflows going at once,
  each with its own goal, GitHub repo and project folder. Start them from the
  PC **Workflows** tab or the phone page **Workflows** button. Each workflow has
  a colored dot: cyan for active, yellow for paused, green for done, red for
  needs you, and gray for stopped. Active workflows take turns, one round each,
  because Clicker has one worker; they do not run at the exact same instant.
  Use buttons on the PC or phone to run or resume, pause, stop, delete or read
  the last result. You can also say "Start a workflow to fix owner/my-game" or
  "Show my workflows". Each workflow uses GitHub tools for its own repo and does
  not undo other projects' work. Workflows are saved across restarts and still
  follow Clicker's safety checks, confirmations, hard limits and provider
  limits.
- **Takes over the PC.** Say what you need and Clicker opens and runs any program
  on your computer, clicks, types, presses keys, reads the screen, checks its
  work and keeps going step by step. It can watch the screen and work in the
  background while you do other things, and you can pause or stop it at any time.
- **Uncensored AI, free and local.** Turn on **Uncensored mode** in Settings
  for direct adult answers with fewer extra refusals, lectures and warnings,
  including mature themes, dark fiction, crude humor and strong language. Then
  pick **Ollama abliterated uncensored on this PC (free, with PC tools)**. It
  uses `abliterant/qwen3.5-rana:9b`, an abliterated Qwen 3.5 9B model with
  vision, thinking and tool calling. It is free, runs offline on your own PC,
  and needs Ollama 0.40.5 or newer and about 6.5 GB of disk. Run this once:
  `ollama pull abliterant/qwen3.5-rana:9b`. If your PC has 8 GB RAM, use the
  smaller `huihui_ai/qwen3-abliterated:8b` instead (about 5 GB). Google Gemini
  still has Google's own filters, and no model is truly without any filter. The
  app still refuses sexual content about minors, serious harm to real people,
  malware and real private data.
- **Dictate anywhere.** Press `Ctrl + Alt + D`, speak, press it again. Your words
  are typed into the app that had the focus. `Ctrl + Alt + V` talks to Clicker.
- **Drive the PC like Skydive.** Clicker looks at the screen, then moves the
  mouse, clicks, types, presses keys, scrolls, opens apps, switches windows and
  checks the screen again. A small progress bar at the top of the screen shows
  what it is doing right now, and it says it out loud.
- **Pause, stop or redirect.** While Clicker works, press `Ctrl + Alt + P` to
  pause and continue, or `Ctrl + Alt + Space` to stop. Then ask again to change
  direction.
- **Annotate the screen.** Clicker can draw circles, boxes, arrows, lines and
  short notes over any app while it explains or teaches. These marks stay
  click-through, so you can keep working.
- **Windows, clipboard and media.** List open windows, focus or close one, read
  or set the clipboard, save screenshots, lock the screen, read PC info, and
  press volume and music keys.
- **All-in-one coding partner.** Works inside any editor, IDE or language. It
  maps the project (`project_overview`), reads files, searches the code text
  (`search_in_files`), makes safe small edits (`replace_in_file`), writes new
  files, runs PowerShell builds (with your OK), and checks the project for you
  with `test_project`: Python syntax, JavaScript and HTML script syntax, JSON,
  and it runs your tests when test files exist. It can give you numbered steps
  and mark the spot on screen, or do the work for you and report the result.
- **Web search for anything.** Ask for docs, an error message, library
  versions, examples, tool tips or how-to steps. Clicker searches the web,
  reads the best page and tells you the source link.
- **Game design and development help.** Give an idea and Clicker writes a
  `GAME_DESIGN.md` plan (`game_design_doc`): dream, loop, controls, levels, art
  plan, build checklist and playtest questions. Then it builds the game, makes
  art, checks it with `test_project`, opens it and shares it.
- **Make pictures and art.** Free text-to-image with no key, then open the file.
  Pick a style: anime, pixel art, cartoon, 3D render, watercolor, oil painting,
  cyberpunk, fantasy, sketch, logo, voxel, sticker or minimal. Keep one style
  across a game's art. There is no fixed daily limit on Clicker's side; the
  free image service may ask you to retry when it is busy.
- **Unlimited offline game art (`make_game_art`).** Clicker draws a ready game
  art set with code, with no internet and no limit: `background.png`,
  seamless `tile.png`, pixel `sprite_1.png` and more, `item_coin.png`,
  `item_gem.png`, `item_star.png`, `coin.png` and `icon.png`. Pick theme words
  like neon, space, forest, ocean, candy, lava, ice, gold, robot or desert,
  a style for the background and an accent color. Sprites and items are
  always pixel art. It also writes HTML or SVG designs.
- **Make 3D models.** Ask for a robot, house, tree, sword, coin, cube, sphere,
  cylinder, cone, pyramid, torus or capsule. Clicker writes an OBJ model with
  colors, an MTL material file, and a 3D preview web page you can turn and zoom.
- **Project folders from any idea (`create_project`).** Ask Clicker to start a
  project, app, website, AI project, script, automation or writing project.
  Clicker makes the folder in `Documents\ClickerProjects\<name>` with starter
  code, `README.md`, `PLAN.md`, `TASKS.md` and `AGENTS.md` for AI helpers. AI
  projects get a working `app.py` chat starter, `prompts.py`,
  `config.example.json` and `.env.example` that use a local Ollama model, with
  no key written into the files. Then ask Clicker to add features, run tests and
  fix problems until the job is done.
- **Folders and files.** Clicker can make folders, rename, copy and move files
  and folders, search them, read and write files, and run commands.
- **Mouse drag and drop (`drag_mouse`).** Clicker can move, click, double
  click, scroll and now drag with the left, right or middle mouse button, for
  example to move a file or use a slider. Big tasks can run in a mission.
- **Remake any game as your own.** On the phone games page, tap **Remake as
  my own** on any game or use the **Remake a game as your own** form. On the PC,
  ask Clicker: "Remake Rocket Quest as my own game called Star Hopper with
  faster jumps". Clicker builds a new game in `Documents\ClickerGames\<new
  name>` with the same game kind, fresh code, extra levels, your new title and
  your own images copied over. Every game you make, from any idea, is yours to
  keep, edit, share or install on your phone. Remakes are original games from
  your idea; Clicker does not copy logos, music, characters or files from
  commercial games.
- **Make whole games with levels.** `make_game` writes a complete game folder
  with `index.html`, `levels.js` (3 levels) and `README.txt`. Eight kinds: 2D
  platformer, 2D space shooter, 3D coin game (Three.js), brick breaker, runner,
  memory card match, retro pixel arcade and top-down road racer. Games have
  glowing colors, sounds, particles, keyboard controls and touch controls for
  phones. Ask Clicker to add art with `create_image`, change or add levels in
  `levels.js`, or add 3D models to the game folder. If no kind fits, Clicker
  writes your own custom HTML5 game.
- **All game targets.** `export_game` packages a game for `web` (zip for any
  browser), `mobile` (app manifest, icon, phone readme and zip), `pc`
  (`Play on PC.bat` and zip) or `console` (a real `PORTING_GUIDE.md` for modern
  consoles and old retro machines). Phone and PC builds work today. Real console
  builds need official maker tools and dev kits, which Clicker cannot install,
  and it says so plainly.
- **GitHub projects, directly.** Send a GitHub link. `get_repo` downloads the
  project into `Documents\ClickerProjects`, then Clicker maps it, reads the code,
  re-engineers and improves it, adds features, checks it with `test_project`,
  and zips or shares the result. For your own GitHub repos, ask Clicker to
  check, create or update them with the `github_repo` tool. It checks your git
  login and git name first. Creating a repo makes it private by default. It
  asks you to confirm before it commits or pushes, blocks private files like
  `.env` and very large files, never force pushes, and checks that the pushed
  commit matches GitHub. If git is not signed in, it tells you to run
  `git credential-manager github login` and sign in. If your account cannot
  write to the repo, it says plainly that permission is needed and who to ask.
- **One-click makeover.** The **Improve it** button in the Create tab takes your
  last game or art folder and raises the quality: stronger levels, better art
  style, tests, a fresh export and share link. You can also just type what to
  improve.
- **OpenSky-style quick control.** Simple commands run fast with no AI call:
  `open notepad`, `scroll down 3`, `press ctrl+s`, `type: hello`, `screenshot`,
  `what time is it`, `lock the screen`. Say `show numbers` to number every
  clickable button on the active window, then say `click 2`. That is the
  OpenSky idea, built in.
- **Jarvis, Friday and friendly anime characters.** In Settings pick your
  assistant style: **Clicker** (friendly buddy), **Jarvis** (male butler),
  **Friday** (female Jarvis), or anime-style buddies **Sakura** (cheerful),
  **Yuki** (cool), **Mika** (playful) and **Kenji** (hero). Each one changes the
  words and the default voice.
- **All voices inside the app, plus your own voices.** When you install the app
  it already includes 70+ free voices (British, American, Australian, anime,
  multilingual and more; see the list below). Open **Voice Studio** on the phone
  page or **Voice** in Settings on the PC. Pick a voice, tap **Preview**, or
  create your own custom voice: give it a name, pick a base voice, set speed
  and pitch, and save it. Custom voices are stored in your config and work on
  the PC and phone. The phone plays voices through your PC (server TTS) so all
  voices sound the same there; if that fails it uses the phone's built-in
  voice. Phone built-in voice is also a choice in Voice Studio for offline use.
- **British and more neural voices.** Pick from these
  free neural voices: British men (**Ryan**, **Thomas**, **Oliver**) and women
  (**Sonia**, **Libby**, **Maisie**, **Hollie**); **Australian** (**Natasha**,
  **William**); plus New Zealand, Irish, Canadian, South African, Indian and
  Singapore English voices. More voices from around the world: **Kenyan**
  (Asilia, Chilemba), **Nigerian** (Ezinne, Abeo), **Filipino** (Rosa, James),
  **Hong Kong** (Yan, Sam) and **Tanzanian** (Imani, Elimu). More American
  voices have different moods: **Christopher** (deep, steady), **Eric** (calm),
  **Roger** (lively), **Steffan** (clear narrator), **Ava**, **Emma**,
  **Andrew** and **Brian** (expressive and multilingual). There are also
  anime-style voices (lively, youthful and Japanese-accented choices: **Ava**,
  **Ana**, **Michelle**, **Aria**, **Emma**, **Jenny**, **Guy**, **Andrew**,
  **Brian**, **Nanami**, **Keita**). These are free Microsoft voices, not copies
  of real film actors. They need internet and use the free `edge-tts` package. When offline,
  Clicker falls back to the Windows voice, preferring any matching voice on the
  PC. Choose **Windows built-in voices only** for offline talking.
- **Siri-style, Gemini-style and Google Assistant-style voices and assistants.** Pick an assistant style in **Settings > Assistant** on the PC or **Voice Studio > Assistant style** on the phone: **Siri-style** (calm, concise), **Gemini-style** (bright, helpful) or **Google Assistant-style** (quick helper). Voice Studio also has matching voice styles: Siri-style (US woman or man, British woman or man), Gemini-style (US woman or man), and Google Assistant-style accents (US woman or man, British, Australian and Indian). These are original free neural voices with a similar style; they are not real Apple, Google or Gemini voices. For real voices already on your phone, open **Voice Studio > Phone built-in voices**: Android may list Google speech voices, and Safari on iPhone may list Siri voices when iOS offers them. If your phone does not offer them, they do not show. With the app plugin, the Android app lists its system text-to-speech voices too.
- **All colors and your own color.** Clicker has its own signature magenta
  glow color. Under **Color** in Settings on the PC or **Colors** on the phone
  page, pick from 30+ colors including Clicker signature, cyan, blue, green,
  purple, pink, red, orange, gold, teal, ice white, rainbow, mint, coral, rose,
  sky, amber and more. Or type any custom hex color like `#ff8800`. The orb,
  progress bar, answer cards, ask bar, panel and phone page all use it.
- **Jarvis on your phone: press and talk.** On the phone page tap the big
  **Jarvis — tap and talk** button (or **Call Jarvis**). It opens a voice call
     with Jarvis: Jarvis greets you, listens to what you say, answers out loud
   with the chosen voice, and keeps listening until you hang up. It works over
   your Wi-Fi from your PC while Clicker is running. For mobile data anywhere,
   use the **Anywhere** link below. On Android or iPhone web speech is used for
   listening and the server voice is used for speaking.
- **Call and work from anywhere (Anywhere link).** On the PC open tray > **Show
  phone link and code** and tap **Start anywhere link** (or on the phone page tap
  **Anywhere** > **Start anywhere link**). Clicker opens a free HTTPS link with
  Cloudflare's quick tunnel, so the phone page, Jarvis calls, chat and project
  work also work on mobile data away from home. It needs internet and the PC on
  with Clicker open. The first time it downloads a free Cloudflare helper (about
  60 MB, one time, saved in `%APPDATA%\Clicker\cloudflared.exe`). The link can
  take a few seconds to start working. It is random, changes each time it
  starts, and is not a permanent web host. Your phone code still protects it. Tap **Stop anywhere
  link** when done. After the helper is installed, Clicker starts the tunnel at
  launch when `anywhere` is true (the default). Set `anywhere` to `false` in
  `config.json` to turn automatic start off.
- **Work on projects and install them on your phone from GitHub.** Ask Jarvis
  on the phone to work on your project, or open **My projects** on the phone
  page. Pick a game or web project and tap **Publish to GitHub and install**.
  Clicker adds phone install files (manifest, service worker, icons and an
  **Install app** button) when missing, pushes the folder to your public GitHub
  repo, turns on GitHub Pages and gives you a link like
  `https://yourname.github.io/your-project/`. Open that link on any phone and
  install it from anywhere. On the PC say "publish my game to GitHub and give
  me an install link" or use `github_repo` with action `publish`. It needs git
  and a signed-in GitHub account on the PC, and a public repo (Clicker will not
  make a private repo public without your OK). GitHub Pages can take about a
  minute the first time. On Android Chrome tap **Install app** or **Add to Home
  screen**; on iPhone Safari tap **Share** > **Add to Home screen**.
- **Say it as you dream it.** Describe any game, art or design in your own
  words, like "a game about a cat astronaut who collects stars on the moon".
  Clicker picks the best kind or builds a custom one, picks the title, colors,
  levels, art and rules to match, opens it, zips it and shares it.
- **Game Studio and Art Studio in the panel.** Open the panel, click **Create**,
  pick a kind, type a title and optionally your idea, then click **Make my game**.
  Clicker drives the PC and builds it for you inside the app. The Art and Design
  Studio makes posters, cards, one-page websites and SVG logos with
  `make_design`.
- **Share to any PC or phone.** `share_folder` starts a web link for the folder
  on your Wi-Fi so a phone can play it in the browser. It saves a QR code image
  and adds a "download as zip" link. `zip_folder` makes a zip file you can send
  anywhere. `stop_share` stops the link.
- **Call Clicker from your phone.** Clicker serves a phone chat page on your
  Wi-Fi with a short code. Open the link, talk or type, and have a real
  conversation from your phone: ask it to code, vibe code a game, brainstorm
  ideas, take a screenshot, improve your last game, or check your stream.
- **Streamer coach.** Clicker remembers who you are as a streamer (name,
  platform, games, followers, average viewers, schedule, setup, goals) and gives
  you the honest truth about your size plus a 7-day growth plan, OBS and audio
  quality tips, overlay ideas and content ideas. The panel has a **Stream** tab
  with **Coach me**, **Quality tips** and **Ideas** buttons.
- **Vibe coding and brainstorming.** Say "vibe code" and Clicker builds the
  idea end to end, tests it and tells you how to run it. Ask to brainstorm and
  it pitches 3 game ideas, then builds the one you pick.
- **Search and read the web.** Free web search, page reading and today's weather
  for any city.
- **Remember, remind and schedule.** Facts, reminders on repeat, and scheduled
  tasks that Clicker does by itself. Skills let it learn a workflow and reuse it.
- **Bluetooth headphones.** Pair any headphones once in Windows Settings >
  Bluetooth & devices > Add device. Then ask Clicker to list, connect or
  disconnect your Bluetooth headphones, for example "Connect my V60044BT
  headphones" or "What Bluetooth headphones do I have?". Clicker asks Windows
  to connect them the same way the Connect button does. The headphones must be
  on and near the PC; a brand-new set needs pairing in Windows once. Clicker
  talks and listens through the Windows default speaker and microphone, so
  choose your headphones as the default sound device in Windows to hear
  Clicker in them. A headset that only uses a special LE Audio mode may not
  show a normal Bluetooth audio connection; Windows Settings can connect it.
- **Bluetooth check, repair and radio control.** If Bluetooth has pairing or
  connection trouble, ask Clicker to **check Bluetooth** or **fix my Bluetooth**.
  It checks the Bluetooth services, radio, adapter, Windows device errors and
  paired devices. **Repair** starts stopped Bluetooth services, turns Bluetooth
  on or restarts the radio, restarts a problem adapter when Clicker has
  administrator rights, and reconnects the named or only paired headset, then
  checks the answer. You can also say **turn Bluetooth on**, **turn Bluetooth
  off** or **restart Bluetooth**. If a pairing is stale, ask Clicker to
  **forget my <name> Bluetooth device**; then it opens Bluetooth settings. Put
  the device in pairing mode, click **Add device** and accept the code or PIN.
  Windows needs you to approve a new pairing on screen, so Clicker cannot enter
  the PIN or silently pair a brand-new device. Clicker says plainly when a fix
  still needs administrator rights or a step from you.
- **Smart home with Home Assistant.** Clicker can control lights, switches,
  fans, climate, media players, covers, scenes and scripts through your own
  Home Assistant. Open **Panel > Home > Smart home**, enter your Home Assistant
  URL and a long-lived access token (Home Assistant profile > Security >
  Long-lived access tokens), and save. Then ask things like "list my smart home
  lights", "turn on the kitchen light", "dim the bedroom lamp to 30 percent",
  "set the living room temperature to 21" or "run the movie night scene".
  You can also set `HOME_ASSISTANT_URL` and `HOME_ASSISTANT_TOKEN` (or
  `HASS_URL` and `HASS_TOKEN`) in the environment. Locks are blocked for
  safety; use the Home Assistant app for door locks. Clicker needs network
  access to your Home Assistant server.
- **Daily briefing.** Tap **Brief me** on Panel > Home, or say "Good morning"
  or "Give me my daily briefing". Clicker uses `daily_briefing` to gather the
  date and time, weather for your city if you give one, PC memory, disk and
  battery, pending reminders and tasks, today's meetings, missed calls, recent
  notes, connected devices, your saved plans, active workflows and smart home
  status.
- **Notes, meetings and missed calls.** Tap **Notes** on the phone page or
  **Notes & meetings** on Panel > Home, or ask Jarvis to save a note, add a
  meeting or show your schedule. Notes, meetings and missed calls are saved on
  the PC and appear in the briefing. On Android, open the phone page or the
  standalone app, allow Phone permission and tap **Sync missed calls** (or say
  "Missed calls" in the standalone app). The app reads missed calls from the
  last 7 days. Some Android phones block the call log; Clicker never invents
  calls.
- **Device status from PC, phone and tablet.** Any phone or tablet that opens
  the Clicker phone page or connects with the Clicker app reports its battery,
  charging state, storage, model and last-seen time to the PC. Ask "what
  devices are connected" or use `device_status`; the briefing also lists them.
  A tablet uses the same page or app and is detected as a tablet by screen
  size. Clicker shows status only from devices that actually connect to it.
- **Avatars and app icon.** Pick the Jarvis shape in PC Settings > Avatar or
  tap **Avatar** on the phone page or Android app: orb, hexagon, diamond, star,
  shield or robot. The phone page changes the PC desktop pet too. The standalone
  phone app keeps its own avatar choice. The app icon is a red and blue
  Jarvis-style arc reactor with a cursor, used on Android, Windows, the tray and
  the download pages.
- **Colors across the whole UI.** Pick a color in PC Settings > Color, tap
  **Colors** on the phone page, or tap **Color** in the standalone Android app.
  The PC ask bar, panel, overlay, pet, phone chat, games page, schedule page,
  workflows page and standalone phone app all use the selected Clicker color.
  The standalone app includes the same named themes plus any hex color.
- **Your own Clicker folder.** In PC Settings > **Clicker folder**, pick any
  folder (or set `base_dir` / `CLICKER_OUTPUT_DIR`). Clicker saves games,
  designs, projects, models, art and pictures in Games, Designs, Projects,
  Models and Pictures inside that folder. Leave it empty to keep the old
  Documents folders. Existing env overrides like `CLICKER_GAMES_DIR` still
  work.
- **Open almost any PC app by name.** `open_app` works with the built-in app
  names and also searches your Windows Start Menu shortcuts by full or partial
  name, so "open Spotify" or "open Word" finds the installed app. Window tools
  can list, focus and close open windows; screen, mouse, keyboard, clipboard,
  file and PowerShell tools cover the rest.
- **Daily tasks that run by themselves.** Set a task name, time and repeat
  (every day, weekdays, weekly or once) in one place:
  - On the phone page, tap **Schedule tasks**. Fill in what Clicker should do,
    the time and **Every day**, then tap **Save scheduled task**. Each task has
    **Run now** and **Delete** buttons and shows its next run and last result.
  - On the PC panel, open **Reminders** and tap **New task**. **Run now**,
    **Result**, **Done** and **Delete** work there too.
  - Or just tell Clicker: "Every day at 9 AM, check my schedule and give me a
    plan." Clicker saves it with `add_routine`.
  Clicker must be open on your PC to run a task. If the PC is off at that time,
  the task runs when Clicker opens next. Results show and speak on the PC and
  are saved so you can read them later.
- **Custom rules.** Standing rules in Settings, like your project folder or
  answer style.
- **Stable start.** Clicker keeps one copy running. If you open Clicker again,
  it tells you it is already running instead of opening extra blinking windows.
  If a task closes Clicker by mistake, the details go to `crash.log` in
  `%APPDATA%\Clicker\`. Press Esc or Stop on the welcome chat to skip it; skipped
  chats do not come back on the next start.
- **Desktop pet, panel and tray icon.** The pet shows listening, thinking,
  working and speaking. The panel has Home (activity), Reminders, Memory and
  Skills. The tray icon has Ask Clicker, Open Clicker Panel, Settings, Stop and
  Quit.
- **Local control bridge.** Other trusted tools on this PC can ask Clicker at
  `http://127.0.0.1:32123` (`/health`, `/ask`, `/stop`, `/panel`).

## Setup

### Run it as a PC program (no Python needed)

1. Take **`dist/Clicker.exe`** from this folder. That one file is the whole
   program. Copy it anywhere you like, for example `Documents\Clicker`, or
   send it to another Windows PC.
2. Double-click `Clicker.exe` to start Clicker. You can right-click it and pick
   **Send to > Desktop (create shortcut)** to keep an icon on your desktop.
3. Windows may show a blue SmartScreen warning, because the program is new and
   not signed. Click **More info**, then **Run anyway**.
4. The Settings window opens. Paste your free Gemini key and click **Save**.
5. Press `Ctrl + Alt + Space` and say or type what you want.

Clicker keeps your settings, memory and phone code in
`%APPDATA%\Clicker`, so updates and restarts keep everything. The program has no
console window, so to see the phone link open the tray icon and click **Copy
phone link** (it is copied to your clipboard and shown at the top of the screen),
or look at the top of the **Home** tab in the panel. The phone secure link needs
`openssl` on the PC: if it is missing, install Git for Windows, or use the plain
`http` link for typing.

### Run from the code (for editing Clicker)

1. Install Python 3.10 or newer from <https://www.python.org/downloads/>.
   In the installer, tick **Add python.exe to PATH**.
2. Get a free Gemini API key at <https://aistudio.google.com/apikey>.
   No card is needed.
3. Double-click `run.bat` in this folder. The first start installs a few free
   Python packages.
4. The Settings window opens. Paste your key and click **Save**.
5. Press `Ctrl + Alt + Space` and say or type what you want.

### Make Clicker.exe again after changes

Run `python -m pip install pyinstaller` once, then `python make_exe.py`. The
new program is written to `dist/Clicker.exe` and gets its icon from the same
arc-reactor icon the phone page uses.

## Use

| Action | How |
| --- | --- |
| Open or close the ask bar | `Ctrl + Alt + Space` |
| Stop the task or close the card | Press `Ctrl + Alt + Space`, click **Stop**, or press `Esc` |
| Pause a running task | `Ctrl + Alt + P` (press again to continue) |
| Start or stop voice input | Click **Talk** / **Stop**, or press `Ctrl + Alt + V` |
| Dictate into the app in front | `Ctrl + Alt + D` to start and to stop |
| Copy the answer | Click **Copy** |
| Open the panel | Tray icon, or ask "Open your panel" |
| Change settings | Click **Settings** |

Example requests:

- "Make a platformer game called Star Run in Documents\\Games\\StarRun, then share it so I can play it on my phone."
- "Make a 3D robot model, save it in Documents and show me the preview."
- "Make a 3D coin collecting game with a dragon theme, draw a dragon logo image for it, and give me a zip file."
- "Open Notepad, type a short poem about rain, and save it on my Desktop as rain.txt."
- "Look at this screen and draw a circle around the Export button, then explain the steps to export an MP4."
- "Search the web for the latest Python release and read the official page."
- "What is the weather in London today?"
- "Summarize what I copied and put the short version back on my clipboard."
- "Help me with my project in Documents\\site: find the bug, fix it and run the tests."
- "Remind me at 3 PM to send Alex the draft. Every weekday at 8, sum up the tech news."
- "Remember how to do this: open Notepad, type a note, and save it on the Desktop."

## Free options and safety

- **Providers.** Clicker Free is the default and needs no key: it uses a free
  public online AI service (about one reply every 45 seconds per network when
  busy). Ollama on this PC is free, unlimited and offline, with PC tools; you
  need to install Ollama and pull a model. Gemini (your own free key) adds
  vision and voice input. OpenRouter has free vision models. Images use free
  Pollinations. Web search, page reading, weather, 3D, games, projects, voices
  and zip files need no key. No feature is held back for a paid plan.
- **Switches.** In **Settings** you can turn off mouse and keyboard control,
  file access, commands, the pet, or voice replies. "Ask me before Clicker runs
  a command" is on by default, and deleting a file always asks first.
- **Blocked actions.** Disk format, deleting system folders, shutting down, and
  deleting system folders or drive roots are blocked.
- **Sharing is local.** `share_folder` serves only on your own network. A phone
  must be on the same Wi-Fi. Windows may ask to let Python through the firewall
  for private networks the first time.
- **Data.** Screenshots go to your AI provider only when you ask. Facts,
  reminders, skills and activity stay in `%APPDATA%\Clicker\`.
- **Games and 3D previews** load Three.js from a free CDN, so the 3D game and
  the 3D preview need internet the first time. The two 2D games work offline.

## Phone remote (Android and any phone) and waking your PC

### Clicker APK for Android

- Scan the Android QR code on the download page or run
  `python make_downloads.py` and open `dist/clicker_download_qr.html`, or use
  `qr_android_apk.png`. The QR opens the GitHub APK download directly. You can
  also use **`dist/Clicker.apk`** from the build folder. Tap the APK to install.
  Allow "Install unknown apps" when Android asks. It needs Android 8 or newer.
- On iPhone and iPad, scan `qr_ios_install.png` or the phone QR in the Clicker
  window, open the link in Safari, tap Share > Add to Home Screen, then paste
  your phone link. The iPhone page uses Safari's Home Screen web app mode.
- Open **Clicker** and pick one of two modes:
  - **Use Clicker on this phone**: phone-only mode. It works without your PC.
    Tap **AI** to pick Clicker Free, Freebuff AI, ChatGPT / OpenAI, Claude /
    Anthropic, DeepSeek, Google Gemini, OpenRouter or Any AI and save your key
    on the phone. It can chat,
    open apps, check battery and storage, open phone settings, use voice, and
    read or tap the screen when phone control is on. Quick commands like
    "open YouTube", "phone info", "battery", "wifi" and "read screen" work
    without a key.
  - **Connect to your PC**: paste your PC phone link (tray icon -> **Copy phone
    link**, like `https://10.0.0.243:8766/?code=AFVV9V`), then tap **Connect**.
    Connected mode shares one memory, chat history, reminders, personas, voices
    and colors with the PC program, so Clicker knows you on both devices.
- If the saved PC link does not answer, the app opens phone-only mode so the
  phone still works. Tap **PC** to try the computer again or change the link.
- It adds Android speech input and speech output. Tap **Call Clicker** for a
  free voice call over Wi-Fi: talk back and forth like a phone call, with a
  timer and Hang up. This is an in-app call, not a real phone number. Real
  phone numbers and mobile calls need a paid calling service.
- New chips: **Plan my day**, **My schedule**, **Stream schedule**, **Where
did I leave off?** and   **Phone control**, **Organize phone** and **Mode**. **Change PC** lets you point the app
  at another PC link.
- Rebuild after code changes with `python make_apk.py` (uses Android Studio's
  tools on this PC).

### Phone control: open and play apps from your phone

Clicker can open any app installed on your phone, including games from Google
Play, when you use the Clicker Android app and turn on two Android permissions:

1. Open the Clicker Android app and tap **Phone control**.
2. Tap **1. Turn on phone control**. In Android Settings, open **Accessibility**
   (on some phones: Installed apps > Installed services), tap **Clicker phone
   control**, and turn it on.
3. Tap **2. Allow floating bubble**. Turn on **Display over other apps** (or
   **Appear on top**) for Clicker.
4. Tap **3. Show floating bubble**. A small **Clicker** bubble stays on top of
   other apps.
5. Open any app or game (use **Open <app name>** on the Phone control panel, or
   your home screen). Tap the **Clicker** bubble to open its panel. Tap **Read**
   to read the screen. Tap an item like **Tap: Play** to tap that button in the
   app. Use **Back**, **Home**, and **Apps** too.

Android blocks one app from controlling another app unless the user turns on
Accessibility. That is why the first step is needed. Clicker cannot bypass
logins, payments or anti-cheat, and it cannot earn rewards in games. Games that
draw only pictures (no readable buttons) may not give Clicker anything to tap,
and fast action games usually need a human player. Only the Clicker Android app
has phone control; Chrome on the phone does not.

### Organize and control your phone with Jarvis

Tap **Organize phone** on the phone page to see battery, storage, app count and
phone model, open phone settings shortcuts (Wi-Fi, Bluetooth, mobile data,
storage, battery, apps, sound, display, notifications, location, security,
accessibility), open any app, or open its **App info** to clear cache or
uninstall. Tap **Ask Jarvis to organize my phone** to let Jarvis check the phone,
make a plan and do steps with it. While the Clicker Android app is open on the
phone and connected to your PC, Jarvis can also use `phone_assistant` to check
phone stats, list and open apps, open Android settings, read the screen, tap,
swipe, go Back and Home, and open recent apps, notifications and quick settings.
Android asks you to confirm uninstall, some apps block accessibility, and Clicker
cannot make payments, bypass locks, or bypass Android permissions. Chrome on the
phone can show the organizer, but only the Clicker Android app can control other
apps.

Tap **Mode** on the phone page to turn **Uncensored mode** on or off from the
phone. It gives direct adult answers with fewer extra refusals, but it cannot
remove the AI provider's own filter. For the least filtered help, use **Ollama
uncensored on this PC**. Hard safety limits stay on.

1. Start Clicker on your PC. The console prints two lines, for example
   `Phone remote: http://10.0.0.243:8765/?code=ABCDEF` and
   `Phone secure link: https://10.0.0.243:8766/?code=ABCDEF`.
2. Connect your phone to the same Wi-Fi and open the **secure link** in Chrome on
   Android. Chrome shows a warning first ("Your connection is not private"). Tap
   **Advanced**, then **Proceed to 10.0.0.243**. That is safe here: the page comes
   from your own PC and the certificate is self-signed. The secure link unlocks
   the microphone, voice replies and app install.
3. Type, or tap **Talk** and speak. Allow the microphone when Chrome asks. Your
   messages share history with the desktop Clicker, and the reply comes back to
   the phone and is read out loud when **Speak replies** is on.
4. Install it like an app: Chrome menu (three dots) > **Add to Home screen** or
   **Install app**. It opens full screen with the Clicker icon. On iPhone, use
   Safari's Share > Add to Home Screen; typing works everywhere, and voice
   support depends on the phone browser.
5. The plain `http` link also works for typing on any phone. It shows a green
   banner with the secure link when HTTPS is on. If `openssl` is not found on the
   PC, HTTPS is skipped and the banner is hidden.
6. Android quick actions for your phone: **Wake PC help** lists your PC IP, MAC
   and steps, plus the name of a free Wake-on-LAN app for Android.
7. Make and play games from your phone in one flow:
   - On the phone page tap **Make a game** (or **My games**).
   - Type a title (optional) and your game idea, then tap **Make my game on PC**.
     Clicker builds the game on your PC and saves it in
     `Documents\ClickerGames\<game name>`. The game stays on your PC.
   - Tap **Open on this phone** to play it right away, or **Install on phone** to
     add it to your home screen. Inside the game, tap **Install game**. On
     Android Chrome use menu > **Add to Home screen** or **Install app**. On
     iPhone Safari use Share > **Add to Home Screen**. One-tap install works best
     on the secure `https` link.
   - Every game on the page also has **Remake as my own**. Tap it, type your own
     new title and your idea for the remake, then tap **Make my remake on PC**.
     Clicker saves your own new version in `Documents\ClickerGames` with fresh
     code, extra levels and your own images. Open or install it the same way.
     On the PC, ask Clicker "Remake Rocket Quest as my own game called Star
     Hopper" and it does the same thing.
   - Every game on the page has **Open on this phone** and **Install on phone**
     buttons. To use the Clicker Android app instead, tap **Get Android app** on
     the games page, open `Clicker.apk`, allow install, then open Clicker and
     paste your phone link (tap **Copy phone link**).
   - The page needs the phone code, like the rest of the remote.
8. PC games: Clicker can open a game on the PC and use the mouse and keyboard.
   The `press_key` tool can hold a key down for up to 5 seconds for movement,
   and Clicker looks at screenshots while it plays. Fast action games still
   need the user to play when timing is tight.
9. My projects: tap **My projects** on the phone page to see your web games
   and projects on the PC. Tap **Publish to GitHub and install** to put one on
   your own GitHub with GitHub Pages, then open the HTTPS link on any phone and
   install it. Paste a finished `owner/repo` in **Open a finished GitHub Pages
   link** to open its install page.

**Waking your PC from your phone**: Clicker must be running to answer, and a
fully shut-down PC cannot run it. To wake a sleeping PC:

- Turn on Wake-on-LAN in the PC BIOS and in the network adapter settings
  (Device Manager > Network adapters > Power Management > Allow this device to
  wake the computer).
- Tap **Wake PC help** on the phone page to see your PC's IP and MAC address.
  Put them into a free Wake-on-LAN phone app.
- Add Clicker to Windows Startup: press `Win+R`, type `shell:startup`, and put a
  shortcut to `run.bat` in that folder. Clicker starts again when the PC wakes.

**Outside your home (from anywhere)**: tap **Start anywhere link** in the
phone window on the PC, or **Anywhere** on the phone page. Clicker uses
Cloudflare's free quick tunnel and gives you an HTTPS link that works on mobile
data. The code is already inside the link. Clicker needs the PC on with internet,
and the link changes each time it starts. Anyone with the link and code could
reach the page, so keep the code private and tap **Stop anywhere link** when you
are done. Cloudflare's free quick tunnel is not a guaranteed or permanent host.

Set `phone_port` to `0` in the settings file to turn the phone page off. Change
`phone_code` to pick your own code.

## Settings file

`%APPDATA%\Clicker\config.json` holds settings, including `ha_url` and
`ha_token` for Home Assistant. `HOME_ASSISTANT_URL` and `HOME_ASSISTANT_TOKEN`
(or `HASS_URL` and `HASS_TOKEN`) are used when those fields are empty.
`%APPDATA%\Clicker\memory.json` holds facts, reminders, skills and activity.
Keep them private.

| Field | Meaning |
| --- | --- |
| `provider` | `gemini`, `openrouter`, `ollama` or `custom` |
| `persona` | `clicker`, `jarvis` or `friday` |
| `api_key` | Your API key |
| `base_url`, `model` | API address and model name |
| `hotkey` | Ask bar hotkey, like `ctrl+alt+space` |
| `voice_hotkey`, `dictate_hotkey`, `pause_hotkey` | Other hotkeys (empty turns one off) |
| `custom_instructions` | Your standing rules for Clicker |
| `bridge_port` | Local control bridge port, `0` turns it off |
| `phone_port`, `phone_https_port`, `phone_code` | Phone chat page ports (plain and secure) and code; `phone_port` `0` turns it off, `phone_https_port` `0` turns off the secure link |
| `speak`, `speech_rate` | Spoken replies and speed |
| `voice` | `auto`, a voice key from Settings (British, Australian, anime and more), or `windows` (built-in only) |
| `accent` | App color: `clicker` (signature magenta), `cyan`, `blue`, `green`, `purple`, `pink`, `red`, `orange`, `gold`, `teal`, `ice`, `rainbow` and more, or any hex color like `#ff8800` |
| `custom_voices` | Your own voices: name, base voice, speed and pitch |
| `allow_control` | Mouse, keyboard, apps, windows, clipboard, annotations, lock |
| `allow_files` | Files, images, 3D models, games, zip, sharing, screenshots |
| `allow_commands`, `ask_commands` | Run PowerShell, and ask first |
| `show_pet` | Desktop pet on or off |
| `max_steps` | Most tool rounds for one task |
| `max_image_width`, `max_tokens` | Picture size sent to the AI, and answer limit |

## Check the code

```
python selfcheck.py
```

This checks the parser, key parsing, screenshot and monitors, memory, reminders,
skills, the AI client and tool loop against a fake server, the file, command,
image, web and 3D tools, game creation and levels, zip, the phone share server
and game download, the local bridge, the Skydive annotations and progress bar,
settings, the overlay and the pet. It does not click, type, lock or change your
real windows.

## What is not included

- Live video streaming to the AI like Skydive. Clicker sends a fresh screenshot
  after each step, so it is slower than OpenAI's streaming computer use.
- Wake word listening without the internet or a Gemini key. "Hey Clicker" uses your Gemini key to check each short phrase, and the wake check sends that phrase to Google.
- Copies of real anime characters or their voice actors. The anime buddies are
  original styles with free Microsoft voices, not the real characters.
- Storing website passwords or logging in for you. Clicker can drive your
  browser where you are already signed in, and type what you tell it, but it
  never keeps your passwords.
- Native iPhone (IPA) apps. Clicker publishes web projects to GitHub Pages so
  they install from Safari's Add to Home Screen; an App Store IPA still needs a
  Mac and an Apple Developer account. The Android app installs from the QR code
  in the Clicker window.
- Phone remote from outside your home without internet on the PC or with the PC
  off. The built-in anywhere link needs Clicker open, internet, and Cloudflare's
  free quick tunnel (not guaranteed permanent hosting). Waking a fully shut-down
  PC still needs Wake-on-LAN routing.
- Unlimited AI use with no limits at all. Clicker has no subscription, no paid
  features and no daily cap made by the app. The AI runs on your own provider
  key, and free keys have rate limits. When a free limit is reached, wait a few
  minutes, pick another provider in Settings, or use Ollama on the PC for free
  offline chat. Clicker cannot remove or bypass your provider's limits.
- A model that never refuses anything. An abliterated model refuses much less
  than a normal one, but no AI is guaranteed 100% unfiltered. Google Gemini and
  other hosted providers still apply their own filters. The free local
  abliterated model needs Ollama and a download, and voice input still needs a
  Gemini key. The app's hard limits on serious harm stay in place.
- Tapping or controlling other apps on the phone (games from the Play Store,
  reward or earning apps, banking apps and so on), installing apps from Google
  Play, or earning money or rewards in phone apps. The phone page is a browser
  remote for Clicker itself and the games Clicker built. It has no permission to
  touch other phone apps, and many reward apps forbid automation. Clicker says
  plainly that it cannot do this.
- Email, calendar, smart home and cloud sync.
- Office files (PDF, DOCX, XLSX). Clicker writes HTML, SVG, text, code, OBJ, zip
  and images instead.

## Notes

- Clicker is not made by or connected to HeyClicky, OpenClicky, Clacky, Roamies,
  OpenAI Skydive or any Jarvis project. It is an independent free tool.
- Clicker can control your PC. Watch it while it works.
