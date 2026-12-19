# Clicker for Chrome

Send the current Chrome tab or selected text to Clicker, and let Clicker control the browser page.

## Install from source (unpacked)

1. Keep the `chrome_extension` folder on this PC. You can also unzip `downloads/ClickerChromeExtension.zip` from the Clicker GitHub repo.
2. Open Chrome and go to `chrome://extensions`.
3. Turn on **Developer mode** (top right).
4. Click **Load unpacked** and pick the `chrome_extension` folder.
5. Pin **Clicker for Chrome** to the toolbar (puzzle icon > pin).
6. Start Clicker on the PC and keep it open. The extension connects to the local Clicker bridge at `http://127.0.0.1:32123`.

Chrome does not install unpacked extensions from a zip automatically. Unzip first, then use **Load unpacked**.

## Use the popup

Click the Clicker extension icon on any normal web page:

- **Send tab to Clicker** sends the page title, address, page text and selected text to Clicker. Clicker shows "Chrome tab received" and saves it for the `browser` tool.
- **Send selected text** sends only the selected text. Select text on the page first.
- **Ask Clicker** sends your question with the tab and selected text and starts Clicker on your PC.
- **Refresh** reads the page again after you select new text.
- **Open panel** opens the Clicker Panel on the PC.

Chrome blocks extensions on browser pages such as `chrome://settings`, the Chrome Web Store and other extensions' pages. Open a normal website.

## Control Chrome from Clicker

Ask Clicker in the Jarvis screen, ask bar, phone or PC panel. Clicker uses the `browser` tool:

- "Read my current Chrome tab and summarize it."
- "Click the Download button."
- "Fill the email field with ada@example.com and press enter."
- "Scroll down and find the price."
- "Open example.com in a new Chrome tab."
- "Switch to my GitHub tab."
- "List my Chrome tabs."

The tool actions are: `status`, `tab`, `read_page`, `selection`, `tabs`, `open_url`, `click`, `fill`, `press_key`, `scroll`, `back`, `forward`, `reload`, `switch_tab`, `close_tab`, `find` and `select_text`.

## Safety and limits

- The bridge listens on `127.0.0.1:32123` only. It is not reachable from the internet.
- The extension reads or changes a page only when you send the tab or Clicker sends a command through the local bridge.
- Clicker's safety gate still asks before risky steps such as sending mail, payment pages, deleting files or typing credentials.
- Chrome extensions cannot read or control `chrome://` pages, the Chrome Web Store, other extensions' pages, or most cross-origin frames.
- `press_key` sends keys to the page. Browser-level shortcuts such as Ctrl+L or Ctrl+T are not sent by page events; use `open_url` and `switch_tab` instead.
- Some websites use custom controls or shadow DOM. Clicker says when it cannot find a button or field.
- This extension is not on the Chrome Web Store. Install it unpacked from this folder.
