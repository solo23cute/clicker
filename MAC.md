# Clicker on Mac

Clicker comes from GitHub. These steps run the Clicker Mac launcher on macOS.

## Steps

1. Download the Clicker source from GitHub:
   [github.com/solo23cute/clicker](https://github.com/solo23cute/clicker)
   Tap the green **Code** button, then **Download ZIP**, or run:

   ```bash
   git clone https://github.com/solo23cute/clicker.git
   cd clicker
   ```

2. Open **Terminal** in the Clicker folder.

3. Make the launcher runnable and start it:

   ```bash
   chmod +x run_mac.command
   ./run_mac.command
   ```

   The launcher makes a private Python environment, installs Pillow and qrcode, and
   opens the Clicker for Mac window. Install Python 3 from
   [python.org/downloads](https://www.python.org/downloads/) first. The python.org
   version includes Tkinter for the window.

4. In Clicker for Mac:
   - Type a message in the chat box to talk with AI. Clicker Free needs no key
     (free online chat, about one reply every 45 seconds when busy). For
     unlimited free chat and PC tools, use a local Ollama model. You can also
     add your own free Gemini key for vision and voice input in the config file
     (`~/Clicker/config.json`, or set `GEMINI_API_KEY` in Terminal before
     starting).
   - Tap **Show phone QR codes** to open Clicker on an iPhone, iPad or Android
     phone on the same Wi-Fi.
   - Tap **Open games folder** or **Open projects folder** to find the games and
     projects you make from the phone page.

## What works on Mac

- AI chat (Gemini, OpenRouter, Ollama and other OpenAI-compatible APIs)
- Phone remote: the phone page with chat, games, remakes, project ideas and QR
  codes for iPhone, iPad and Android
- Game maker, remake games, project folders and starter files

## What is Windows only

These parts use Windows screen, mouse, keyboard, audio and Bluetooth APIs and
are not in the Mac launcher yet:

- Moving the mouse, clicking, typing into other apps, screen vision and
  annotations
- Windows hotkeys (Ctrl + Alt + Space), desktop pet and system tray
- Bluetooth headphones tool and Windows settings
- Running self-running PC missions with mouse and keyboard tools
- Voice playback through Windows speech

The Mac launcher was written on a Windows PC. It has not been run on a real Mac
yet. If something fails, open an issue on GitHub with the message shown in
Terminal.
