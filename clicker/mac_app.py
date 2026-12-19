"""Clicker for Mac: chat with AI, run the Clicker phone server, make games and projects.

This is the macOS launcher. It uses only cross-platform Python: Tkinter for the window,
the Clicker phone web server, the game and project builders, and the AI chat API.
Windows-only helpers (mouse and keyboard control, screen vision, Windows hotkeys and
desktop pet) are not included in this Mac mode.
"""

import os
import queue
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from . import ai, config as config_mod, gamekit, projectkit, share
from .phone import PhoneServer, apk_path, install_link, make_code, qr_png

BG = "#04121f"
PANEL = "#0b1f33"
TEXT = "#e6fbff"
MUTED = "#7dd3fc"
ACCENT = "#22d3ee"
ACCENT_DARK = "#0e7490"
ERROR = "#fca5a5"
GOLD = "#f5c15c"


class MacClicker:
    """Small desktop app for macOS that shares the phone page and answers chat."""

    def __init__(self, root):
        self.root = root
        self.cfg = config_mod.load_config()
        if not self.cfg.get("phone_code"):
            self.cfg["phone_code"] = make_code()
            try:
                config_mod.save_config(self.cfg)
            except OSError:
                pass
        self.queue = queue.Queue()
        self.history = []
        self.phone = None
        self.qr_photos = []
        self.status_var = tk.StringVar(value="Starting Clicker for Mac...")
        self.root.title("Clicker for Mac")
        self.root.configure(bg=BG)
        self.root.geometry("820x640")
        self.root.minsize(680, 520)
        self._build()
        self.root.after(100, self._drain)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        threading.Thread(target=self._start_server, daemon=True).start()

    def _build(self):
        tk.Label(self.root, text="Clicker for Mac", bg=BG, fg=ACCENT,
                 font=("Helvetica", 22, "bold")).pack(anchor="w", padx=16, pady=(12, 2))
        tk.Label(self.root, text="Chat with AI, use Clicker on your phone, make games and build projects. "
                                 "Mouse and keyboard control of the computer is a Windows feature.",
                 bg=BG, fg=MUTED, font=("Helvetica", 11), wraplength=760, justify="left").pack(anchor="w", padx=16)

        top = tk.Frame(self.root, bg=PANEL)
        top.pack(fill="x", padx=16, pady=10)
        tk.Label(top, textvariable=self.status_var, bg=PANEL, fg=TEXT, font=("Helvetica", 12, "bold"),
                 wraplength=740, justify="left", anchor="w").pack(anchor="w", padx=12, pady=(10, 4))
        self.link_var = tk.StringVar(value="Phone remote is starting...")
        tk.Label(top, textvariable=self.link_var, bg=PANEL, fg=ACCENT, font=("Menlo", 10),
                 wraplength=740, justify="left", anchor="w").pack(anchor="w", padx=12)
        row = tk.Frame(top, bg=PANEL)
        row.pack(anchor="w", padx=10, pady=8)
        self._btn(row, "Open phone page", self.open_phone)
        self._btn(row, "Copy link and code", self.copy_link)
        self._btn(row, "Show phone QR codes", self.show_qr)
        self._btn(row, "Open games folder", self.open_games)
        self._btn(row, "Open projects folder", self.open_projects)

        chat = tk.Frame(self.root, bg=BG)
        chat.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        self.log = tk.Text(chat, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", wrap="word",
                           font=("Helvetica", 12), padx=10, pady=8, state="disabled")
        scroll = tk.Scrollbar(chat, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        ask = tk.Frame(self.root, bg=BG)
        ask.pack(fill="x", padx=16, pady=(0, 14))
        self.entry = tk.Entry(ask, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat",
                              font=("Helvetica", 14))
        self.entry.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self.entry.bind("<Return>", lambda _e: self.send_chat())
        self.send_btn = self._btn(ask, "Send", self.send_chat)
        self.send_btn.pack(side="right", padx=0)
        self._append("Clicker", "Hello. Ask me anything, or use the buttons above. "
                                "Add your Gemini key or local Ollama in the config file to chat. "
                                "On the phone you can chat, make games and remake games.")

    def _btn(self, parent, text, command):
        button = tk.Button(parent, text=text, command=command, bg=ACCENT_DARK, fg="#ffffff",
                           activebackground=ACCENT, activeforeground=BG, relief="flat", bd=0,
                           font=("Helvetica", 11, "bold"), padx=12, pady=7, cursor="hand2")
        button.pack(side="left", padx=(0, 8))
        return button

    def _append(self, who, text):
        self.log.configure(state="normal")
        self.log.insert("end", "%s: %s\n\n" % (who, text))
        self.log.see("end")
        self.log.configure(state="disabled")

    def _drain(self):
        try:
            while True:
                fn = self.queue.get_nowait()
                try:
                    fn()
                except Exception:
                    pass
        except queue.Empty:
            pass
        self.root.after(100, self._drain)

    def post(self, fn):
        """Run a function on the Tk main thread."""
        self.queue.put(fn)

    def _start_server(self):
        try:
            self.phone = PhoneServer(self)
            self.phone.start()
        except Exception as exc:
            self.post(lambda e=exc: self._server_failed(e))
            return
        self.post(self._server_ready)

    def _server_ready(self):
        if not self.phone or not self.phone.url:
            self.status_var.set("Phone remote is off. Check that port %s is free." % self.cfg.get("phone_port", 8765))
            self.link_var.set("")
            return
        self.status_var.set("Clicker is ready. On the same Wi-Fi, open the link below or scan a QR code with your phone.")
        self.link_var.set("Phone link: %s\nCode: %s" % (self.phone.secure_url or self.phone.url, self.phone.code))

    def _server_failed(self, exc):
        self.status_var.set("Phone remote could not start: %s" % exc)
        self.link_var.set("")

    def _link(self):
        if self.phone and (self.phone.secure_url or self.phone.url):
            return self.phone.secure_url or self.phone.url
        return ""

    def open_phone(self):
        link = self._link()
        if link:
            webbrowser.open(link)
        else:
            self.status_var.set("Phone remote is still starting. Wait a moment and try again.")

    def copy_link(self):
        link = self._link()
        if not link:
            self.status_var.set("Phone remote is still starting. Wait a moment and try again.")
            return
        text = "Clicker phone link: %s\nCode: %s" % (link, getattr(self.phone, "code", ""))
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.status_var.set("Copied the phone link and code.")

    def _make_qr(self, data, size=4):
        raw = qr_png(data, box_size=size)
        if not raw:
            return None
        import base64
        return tk.PhotoImage(data=base64.b64encode(raw).decode("ascii"))

    def show_qr(self):
        link = self._link()
        if not link:
            self.status_var.set("Phone remote is still starting. Wait a moment and try again.")
            return
        win = tk.Toplevel(self.root)
        win.title("Clicker on your phone and iPhone")
        win.configure(bg=BG)
        win.geometry("760x430")
        tk.Label(win, text="Scan with your phone camera", bg=BG, fg=ACCENT,
                 font=("Helvetica", 18, "bold")).pack(anchor="w", padx=16, pady=(12, 2))
        tk.Label(win, text="Same Wi-Fi as this Mac. iPhone and iPad: scan the left code, open it in Safari, "
                           "then tap Share > Add to Home Screen. Android: scan the left code for the web app, "
                           "or the right code to download the Clicker APK when it is in this folder.",
                 bg=BG, fg=MUTED, font=("Helvetica", 10), wraplength=720, justify="left").pack(anchor="w", padx=16)
        row = tk.Frame(win, bg=BG)
        row.pack(pady=10)
        self.qr_photos = []
        left = tk.Frame(row, bg=BG)
        left.pack(side="left", padx=12)
        photo = self._make_qr(link, 4)
        if photo is not None:
            self.qr_photos.append(photo)
            tk.Label(left, image=photo, bg="white").pack()
        tk.Label(left, text="Clicker web app (iPhone, iPad, Android)", bg=BG, fg=TEXT,
                 font=("Helvetica", 10, "bold")).pack(pady=(4, 0))
        tk.Label(left, text="Safari: Share > Add to Home Screen", bg=BG, fg=MUTED,
                 font=("Helvetica", 9)).pack()
        apk = apk_path()
        if apk:
            right = tk.Frame(row, bg=BG)
            right.pack(side="left", padx=12)
            photo2 = self._make_qr(install_link(link, getattr(self.phone, "code", "")), 4)
            if photo2 is not None:
                self.qr_photos.append(photo2)
                tk.Label(right, image=photo2, bg="white").pack()
            tk.Label(right, text="Android app (Clicker.apk)", bg=BG, fg=TEXT,
                     font=("Helvetica", 10, "bold")).pack(pady=(4, 0))
            tk.Label(right, text="Download and install the Android app", bg=BG, fg=MUTED,
                     font=("Helvetica", 9)).pack()
        tk.Button(win, text="Close", command=win.destroy, bg=ACCENT_DARK, fg="#ffffff",
                  relief="flat", padx=14, pady=6, font=("Helvetica", 11, "bold")).pack(pady=8)

    def open_games(self):
        root = gamekit.library_root()
        os.makedirs(root, exist_ok=True)
        self._open_folder(root)

    def open_projects(self):
        root = projectkit.library_root() if hasattr(projectkit, "library_root") else os.path.join(os.path.expanduser("~"), "Documents", "ClickerProjects")
        os.makedirs(root, exist_ok=True)
        self._open_folder(root)

    def _open_folder(self, path):
        try:
            if sys.platform == "darwin":
                import subprocess
                subprocess.Popen(["open", str(path)])
            else:
                webbrowser.open("file://" + str(path))
        except Exception as exc:
            self.status_var.set("Could not open folder: %s" % exc)

    def send_chat(self):
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, "end")
        self._append("You", text)
        self.status_var.set("Thinking...")
        self.send_btn.configure(state="disabled")

        def work():
            try:
                reply = self.ask_ai(text)
            except Exception as exc:
                reply = "Problem: %s" % exc
            self.post(lambda: self._chat_done(reply))

        threading.Thread(target=work, daemon=True).start()

    def _chat_done(self, reply):
        self._append("Clicker", reply)
        self.status_var.set("Ready.")
        self.send_btn.configure(state="normal")

    def ask_ai(self, text):
        """Answer chat text with the configured AI provider. Used by the phone too."""
        reply = ai.ask(text, None, self.cfg, self.history[-10:])
        self.history.append({"role": "user", "content": text})
        self.history.append({"role": "assistant", "content": reply})
        self.history = self.history[-20:]
        return reply

    def remote_ask(self, text, speaker=None):
        reply = self.ask_ai(text)
        self.post(lambda t=text, r=reply: self._append("Phone: " + t, r))
        return reply

    def cancel_running(self):
        pass

    def open_panel(self):
        self.post(self.show_qr)

    def close(self):
        try:
            if self.phone is not None:
                self.phone.stop()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass


def main():
    if sys.platform != "darwin" and os.name == "nt":
        print("This is the Mac launcher. On Windows run: python -m clicker or Clicker.exe.")
    try:
        root = tk.Tk()
    except Exception as exc:
        print("Tkinter is needed for the Clicker window. Install Python 3 from python.org (it includes Tk). (%s)" % exc)
        return 1
    MacClicker(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
