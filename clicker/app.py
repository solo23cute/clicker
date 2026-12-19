"""Clicker main app: hotkeys, ask bar, desktop pet, agent tasks, reminders and panel."""

import base64
import ctypes
import os
import queue
import sys
import urllib.parse
import threading
import time
import traceback
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox

from . import agent, ai, ai_accounts, autonomy, automation, localcmd, memory, modes, realtime as realtime_mod, theme, tutorial, workflows
from .bridge import LocalBridge
from .config import (
    AVATAR_SHAPES,
    PROVIDERS,
    avatar_shape,
    config_path,
    load_config,
    provider_info,
    save_config,
)
from .hotkey import HotkeyThread, parse_hotkey
from .jarvis import JarvisWindow
from .jarvis import JarvisMini
from . import overlay as overlay_mod
from .overlay import LiveBar, Overlay
from . import panel as panel_mod
from .panel import PanelWindow
from .personas import (EDGE_VOICE_CHOICES, EDGE_VOICE_LABELS, PERSONAS, PERSONA_LABELS, add_custom_voice,
                       edge_voice, persona_key, persona_name, voice_choices, voice_key_for_label,
                       voice_prefer, voice_settings)
from .phone import PhoneServer, apk_path, install_link, make_code, qr_png
from .share import stop_shares
from .pet import DesktopPet
from .prompt import speech_text, split_response
from .screen import (
    capture_jpeg,
    cursor_pos,
    monitor_for_point,
    set_dpi_aware,
    virtual_screen,
)
from .tray import start_tray
from .voice import Recorder, Speaker
from .wake import WakeListener

_INSTANCE_HANDLE = None


def _single_instance_guard(name="Local\\ClickerDesktopApp", notify=True):
    """Keep one copy of Clicker running so windows, hotkeys and ports do not fight."""
    global _INSTANCE_HANDLE
    if os.name != "nt":
        return True
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.GetLastError.restype = ctypes.c_uint32
        handle = kernel32.CreateMutexW(None, False, str(name))
        if not handle:
            return True
        if kernel32.GetLastError() == 183:
            if notify:
                try:
                    ctypes.windll.user32.MessageBoxW(
                        None,
                        "Clicker is already running.\n\nLook for the Clicker orb on your screen or the "
                        "Clicker icon in the system tray.\nPress Ctrl+Alt+Space to open the ask bar.",
                        "Clicker", 0x40)
                except Exception:
                    pass
            return False
        _INSTANCE_HANDLE = handle
        return True
    except Exception:
        return True


def _write_crash_log():
    """Save details if Clicker hits a problem, then tell the user where they are."""
    text = traceback.format_exc()
    folder = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Clicker")
    path = os.path.join(folder, "crash.log")
    try:
        os.makedirs(folder, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n--- %s ---\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
    except Exception:
        pass
    try:
        if os.name == "nt":
            ctypes.windll.user32.MessageBoxW(
                None,
                "Clicker hit a problem and closed.\n\nDetails were saved in %s" % path,
                "Clicker", 0x10)
    except Exception:
        pass
    return path


BAR_W = 800
BAR_H = 96

HANDS_FREE_SILENCE = 1.1   # quiet seconds after speech before Hands-free sends the turn
HANDS_FREE_MIN_VOICE = 0.15  # speech seconds needed before Hands-free counts a turn
HANDS_FREE_WAIT = 12.0     # all-quiet seconds before Hands-free starts listening again
HANDS_FREE_MAX = 45.0      # longest single turn in Hands-free mode

BG = "#04121f"
PANEL = "#0b1f33"
FIELD = "#0b1f33"
TEXT = "#e6fbff"
MUTED = "#7dd3fc"
ERROR = "#fca5a5"
ACCENT = "#22d3ee"
ACCENT_DARK = "#0e7490"
GOLD = "#f5c15c"


class InputBar:
    """Small always-on-top bar next to the mouse where the user types or talks."""

    def __init__(self, app):
        self.app = app
        self.visible = False
        self.recording = False
        self.record_mode = "ask"
        self.hands_free = False
        self.wake_turn = False
        self._loop_job = None
        self.pal = None
        self.buttons = {}
        self.win = tk.Toplevel(app.root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="#22d3ee")
        self.outer = tk.Frame(self.win, bg=BG)
        self.outer.pack(fill="both", expand=True, padx=2, pady=2)
        self.status = tk.Label(
            self.outer, text="Ask %s about your screen" % persona_name(app.cfg), bg=BG, fg=MUTED,
            font=("Segoe UI", -12), anchor="w",
        )
        self.status.pack(fill="x", padx=12, pady=(8, 2))
        row = self.row = tk.Frame(self.outer, bg=BG)
        row.pack(fill="x", padx=10, pady=(0, 10))
        self.entry = tk.Entry(
            row, bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat",
            font=("Segoe UI", -15), highlightthickness=0, disabledbackground="#081a2b",
            disabledforeground="#64748b",
        )
        self.entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(2, 8))
        self.talk_btn = self._button(row, "Talk", self.toggle_talk, accent=True)
        self.hands_free_btn = self._button(row, "Hands-free", self.toggle_hands_free)
        self.copy_btn = self._button(row, "Copy", app.copy_answer)
        self.gear_btn = self._button(row, "Settings", lambda: app.open_settings())
        self.stop_btn = self._button(row, "Stop", app.close_all)
        self.entry.bind("<Return>", lambda _e: app.submit())
        self.win.bind("<Escape>", lambda _e: app.close_all())
        self.win.protocol("WM_DELETE_WINDOW", app.close_all)
        self.apply_theme(theme.palette(app.cfg))

    def apply_theme(self, pal):
        """Recolor the ask bar to match the chosen Jarvis color."""
        self.pal = pal
        self.win.configure(bg=pal["core"])
        self.outer.configure(bg=pal["dark"])
        self.status.configure(bg=pal["dark"], fg=pal["bright"])
        self.row.configure(bg=pal["dark"])
        self.entry.configure(bg=pal["panel"], fg="#e6fbff", insertbackground=pal["bright"],
                            disabledbackground=pal["dark"])
        for name, button in self.buttons.items():
            if name == "Talk" or (name == "Hands-free" and self.hands_free):
                button.configure(bg=pal["ring"], fg="#04121f", activebackground=pal["core"],
                                 activeforeground=pal["dark"])
            else:
                button.configure(bg=pal["panel"], fg="#e6fbff", activebackground=pal["ring"],
                                 activeforeground="#e6fbff")

    def _button(self, parent, text, command, accent=False):
        button = tk.Button(
            parent, text=text, command=command,
            bg="#0e7490" if accent else PANEL, fg=TEXT,
            activebackground="#22d3ee", activeforeground="#04121f",
            disabledforeground="#64748b", relief="flat", bd=0,
            font=("Segoe UI", -12), padx=9, pady=6, cursor="hand2",
            highlightthickness=0,
        )
        button.pack(side="left", padx=3)
        self.buttons[text] = button
        return button

    def show(self):
        cx, cy = cursor_pos()
        mx, my, mw, mh = monitor_for_point(cx, cy)
        x = max(mx + 8, min(cx - 120, mx + mw - BAR_W - 8))
        y = cy + 26
        if y + BAR_H > my + mh - 8:
            y = cy - BAR_H - 26
        y = max(my + 8, min(y, my + mh - BAR_H - 8))
        self.win.geometry("%dx%d+%d+%d" % (BAR_W, BAR_H, int(x), int(y)))
        self.visible = True
        self.win.deiconify()
        self.win.lift()
        self.win.attributes("-topmost", True)
        self.win.update_idletasks()
        self.win.focus_force()
        self.focus_entry()
        if not self.app.busy and not self.recording:
            self.set_status("Ask %s anything. Type, click Talk, or turn on Hands-free. Hover the orb for its state."
                            % persona_name(self.app.cfg))

    def hide(self):
        self.recording = False
        self.hands_free = False
        self.wake_turn = False
        self._cancel_loop_tick()
        self.talk_btn.config(text="Talk")
        self.hands_free_btn.config(text="Hands-free")
        self.visible = False
        self.win.withdraw()
        if self.pal:
            self.apply_theme(self.pal)

    def get_text(self):
        return self.entry.get()

    def clear_text(self):
        self.entry.delete(0, "end")

    def set_status(self, text, error=False):
        self.status.config(text=text, fg=ERROR if error else MUTED)

    def set_error(self, text):
        self.set_status(text, error=True)

    def focus_entry(self):
        try:
            self.entry.focus_force()
        except Exception:
            pass

    def set_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        self.entry.config(state=state)
        self.talk_btn.config(state=state)
        self.copy_btn.config(state=state)

    def set_busy(self, busy):
        self.set_enabled(not busy)

    def toggle_talk(self):
        if self.recording:
            self.stop_talk()
        else:
            self.start_talk()

    def toggle_hands_free(self):
        """Turn continuous talk on or off. When on, Clicker listens again after each answer."""
        if self.hands_free:
            self.stop_hands_free("Hands-free is off. Type your message, or click Talk.")
            return
        self.hands_free = True
        self.hands_free_btn.config(text="Hands-free: ON")
        self.apply_theme(theme.palette(self.app.cfg))
        if self.app.busy:
            self.set_status("Hands-free is on. I will listen when this answer is done.")
        elif self.recording:
            self.set_status("Listening\u2026 speak now. I send your message when you pause.")
            self._schedule_loop_tick()
        else:
            self.start_talk()

    def stop_hands_free(self, note=None):
        """Turn Hands-free off and drop any recording that is still open."""
        self.hands_free = False
        self.wake_turn = False
        self._cancel_loop_tick()
        if self.recording:
            self.recording = False
            self.talk_btn.config(text="Talk")
            try:
                self.app.recorder.cancel()
            except Exception:
                pass
            self.app.set_pet("idle")
        self.hands_free_btn.config(text="Hands-free")
        self.apply_theme(theme.palette(self.app.cfg))
        if note:
            self.set_status(note)

    def _cancel_loop_tick(self):
        job = self._loop_job
        self._loop_job = None
        if job is not None:
            try:
                self.win.after_cancel(job)
            except Exception:
                pass

    def _schedule_loop_tick(self, delay=100):
        self._cancel_loop_tick()
        try:
            self._loop_job = self.win.after(delay, self._hands_free_tick)
        except Exception:
            self._loop_job = None

    def _hands_free_tick(self):
        """While Hands-free or a wake turn listens, stop the turn when the speaker pauses."""
        self._loop_job = None
        if not self.recording or not self.visible:
            return
        if not (self.hands_free or self.wake_turn):
            return
        if self.record_mode != "ask":
            return
        rec = self.app.recorder
        now = time.time()
        started = float(getattr(rec, "started_at", now) or now)
        loud_at = float(getattr(rec, "last_loud_at", 0.0) or 0.0)
        loud_secs = float(getattr(rec, "loud_seconds", 0.0) or 0.0)
        elapsed = now - started
        if loud_secs >= HANDS_FREE_MIN_VOICE and loud_at and (now - loud_at) >= HANDS_FREE_SILENCE:
            self.stop_talk()
            return
        if loud_secs < HANDS_FREE_MIN_VOICE and elapsed >= HANDS_FREE_WAIT:
            self.recording = False
            self.talk_btn.config(text="Talk")
            self.wake_turn = False
            try:
                rec.cancel()
            except Exception:
                pass
            self.app.set_pet("idle")
            if self.hands_free:
                self.set_status("I did not hear you. Listening again\u2026")
                self._schedule_retry()
            elif getattr(self.app, "tutorial_step", None):
                self.set_status("I did not hear you. Try again, or type your answer.")
            else:
                self.set_status("I did not hear you. Say \"Hey Clicker\" again.")
            return
        if elapsed >= HANDS_FREE_MAX:
            self.stop_talk()
            return
        self._schedule_loop_tick()

    def _schedule_retry(self, delay=600):
        self._cancel_loop_tick()
        try:
            self._loop_job = self.win.after(delay, self._hands_free_retry)
        except Exception:
            self._loop_job = None

    def _hands_free_retry(self):
        self._loop_job = None
        if not self.hands_free or not self.visible or self.app.busy or self.recording:
            return
        self.start_talk()

    def start_talk(self, mode="ask", wake=False):
        if self.app.busy or self.recording:
            return
        try:
            self.app.recorder.start()
        except Exception as exc:
            self.set_error("Cannot use the microphone: %s" % exc)
            self.app.set_pet("idle")
            if self.hands_free:
                self.stop_hands_free()
            return
        self.recording = True
        self.record_mode = mode
        self.wake_turn = bool(wake and mode == "ask")
        self.talk_btn.config(text="\u25a0 Stop")
        if mode == "dictate":
            self.set_status("Listening for dictation\u2026 press the dictation hotkey again to stop.")
        elif self.wake_turn and not self.hands_free:
            self.set_status("Listening\u2026 say your question, then pause.")
        elif self.hands_free:
            self.set_status("Listening\u2026 speak now. I send your message when you pause.")
        else:
            self.set_status("Listening\u2026 click Stop when you finish.")
        self.app.set_pet("listening")
        if mode == "ask" and (self.hands_free or self.wake_turn):
            self._schedule_loop_tick()

    def stop_talk(self):
        if not self.recording:
            return
        self.recording = False
        was_wake = self.wake_turn
        self.wake_turn = False
        self._cancel_loop_tick()
        self.talk_btn.config(text="Talk")
        try:
            wav = self.app.recorder.stop()
        except Exception as exc:
            self.set_error("Recording failed: %s" % exc)
            self.app.set_pet("idle")
            if self.hands_free:
                self.stop_hands_free()
            return
        if len(wav) < 8000:
            self.set_status("That recording was too short. Try again.")
            self.app.set_pet("idle")
            if was_wake and not self.hands_free:
                self.set_status("I did not hear you. Say \"Hey Clicker\" again.")
            elif self.hands_free:
                self.set_status("I did not hear enough. Listening again\u2026")
                self._schedule_retry()
            return
        self.set_status("Turning speech into text\u2026")
        self.app.set_pet("thinking")
        self.set_enabled(False)
        cfg = dict(self.app.cfg)
        mode = self.record_mode
        self.app.run_bg(
            lambda: ai.transcribe(wav, cfg),
            lambda text, m=mode: self.got_transcript(text, m),
            lambda msg: self.failed_transcript(msg),
        )

    def got_transcript(self, text, mode="ask"):
        self.set_enabled(True)
        if mode == "dictate":
            self.app.finish_dictation(text)
            return
        self.clear_text()
        self.entry.insert(0, text)
        self.app.submit(text)

    def failed_transcript(self, message):
        if getattr(self, "hands_free", False):
            self.stop_hands_free()
        if not self.app.busy:
            self.set_enabled(True)
        self.app.set_pet("idle")
        self.set_error("Problem: " + message)
        self.focus_entry()


class AccountsWindow:
    """Sign in to ChatGPT and Gemini accounts and switch models for PC and phone."""

    def __init__(self, app, owner=None):
        self.app = app
        self.owner = owner
        self.app.accounts_win = self
        self.win = tk.Toplevel(app.root)
        self.win.title("Clicker AI Accounts and Models")
        self.win.configure(bg=BG)
        self.win.attributes("-topmost", True)
        self.win.geometry("640x690")
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        tk.Label(self.win, text="AI Accounts and Models", bg=BG, fg=TEXT,
                 font=("Segoe UI", -20, "bold")).pack(anchor="w", padx=16, pady=(12, 2))
        tk.Label(self.win, text="Sign in to ChatGPT with Codex and to Google Gemini with the official Antigravity CLI (agy) or a Google AI Studio key. "
                                "Both sign-ins stay saved when you switch. The model you pick works on your PC and on the phone page.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=600, justify="left").pack(anchor="w", padx=16, pady=(0, 4))
        self.current_label = tk.Label(self.win, text="", bg=BG, fg="#fde68a", font=("Segoe UI", -11, "bold"),
                                      wraplength=600, justify="left")
        self.current_label.pack(anchor="w", padx=16, pady=(0, 6))
        self.body = tk.Frame(self.win, bg=BG)
        self.body.pack(fill="both", expand=True, padx=16, pady=2)
        self.msg = tk.Label(self.win, text="", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10),
                            wraplength=600, justify="left")
        self.msg.pack(anchor="w", padx=16, pady=(4, 2))
        row = tk.Frame(self.win, bg=BG)
        row.pack(fill="x", padx=16, pady=(4, 10))
        self._button(row, "Refresh accounts", self.refresh).pack(side="left")
        self._button(row, "Close", self.close, accent=True).pack(side="right")
        self.sections = {}
        self.refresh()
        try:
            self.win.lift()
            self.win.focus_force()
        except Exception:
            pass

    def _button(self, parent, text, command, accent=False):
        return tk.Button(parent, text=text, command=command, bg="#0e7490" if accent else PANEL, fg=TEXT,
                         activebackground="#22d3ee", activeforeground=BG, relief="flat", bd=0,
                         font=("Segoe UI", -10, "bold" if accent else "normal"), padx=10, pady=5,
                         cursor="hand2", highlightthickness=0)

    def _model_menu(self, parent, var, models):
        labels = []
        for m in models or []:
            labels.append("%s (%s)" % (m.get("label") or m.get("id"), m.get("id")))
        if not labels:
            labels = ["No models yet"]
        menu = tk.OptionMenu(parent, var, *labels)
        menu.config(bg=PANEL, fg=TEXT, activebackground="#22d3ee", activeforeground=BG, relief="flat", bd=0,
                    highlightthickness=0, font=("Segoe UI", -10))
        try:
            menu["menu"].config(bg=PANEL, fg=TEXT, activebackground="#22d3ee", activeforeground=BG,
                                font=("Segoe UI", -10))
        except Exception:
            pass
        return menu

    @staticmethod
    def _model_id(var_value, models):
        value = str(var_value or "")
        if value.endswith(")") and " (" in value:
            return value.rsplit(" (", 1)[1].rstrip(")")
        for m in models or []:
            if value in (m.get("label"), m.get("id")):
                return m.get("id")
        return ""

    def refresh(self):
        for child in self.body.winfo_children():
            child.destroy()
        self.sections = {}
        cat = ai_accounts.model_catalog(self.app.cfg)
        cur = cat.get("current", {})
        self.current_label.config(text="Now using on PC and phone: %s — %s" % (cur.get("label") or cur.get("provider") or "free", cur.get("model") or "default"))
        for acc in cat.get("accounts", []):
            provider = acc.get("provider")
            box = tk.Frame(self.body, bg=PANEL, highlightthickness=1, highlightbackground="#12324d")
            box.pack(fill="x", pady=4)
            top = tk.Frame(box, bg=PANEL)
            top.pack(fill="x", padx=10, pady=(8, 2))
            tk.Label(top, text=acc.get("name") or provider, bg=PANEL, fg=TEXT,
                     font=("Segoe UI", -12, "bold")).pack(side="left")
            state = "Connected" if acc.get("connected") else "Not connected"
            tk.Label(top, text=state, bg=PANEL, fg="#86efac" if acc.get("connected") else "#fca5a5",
                     font=("Segoe UI", -10, "bold")).pack(side="right")
            status = tk.Label(box, text=acc.get("status", "") + " " + acc.get("help", ""), bg=PANEL, fg="#9fd8ea",
                              font=("Segoe UI", -9), wraplength=580, justify="left")
            status.pack(anchor="w", padx=10, pady=(0, 3))
            models = acc.get("models") or []
            var = tk.StringVar()
            chosen = (self.sections.get(provider) or {}).get("var")
            entries = []
            if models:
                rec_pc = acc.get("pc_model") or ""
                rec_phone = acc.get("phone_model") or ""
                choose = ""
                if cur.get("provider") == provider and cur.get("model"):
                    choose = str(cur.get("model"))
                elif rec_pc:
                    choose = rec_pc
                for m in models:
                    tags = []
                    if m["id"] == rec_phone:
                        tags.append("good for phone")
                    if m["id"] == rec_pc:
                        tags.append("good for PC")
                    entries.append({"id": m["id"], "label": (m.get("label") or m["id"]) + (" - " + ", ".join(tags) if tags else "")})
                for e in entries:
                    if e["id"] == choose:
                        var.set("%s (%s)" % (e["label"], e["id"]))
                        break
                else:
                    var.set("%s (%s)" % (entries[0]["label"], entries[0]["id"]))
                pick_row = tk.Frame(box, bg=PANEL)
                pick_row.pack(fill="x", padx=10, pady=(0, 4))
                tk.Label(pick_row, text="Model", bg=PANEL, fg="#9fd8ea", font=("Segoe UI", -9)).pack(side="left", padx=(0, 4))
                self._model_menu(pick_row, var, entries).pack(side="left", fill="x", expand=True)
                btn_row = tk.Frame(box, bg=PANEL)
                btn_row.pack(fill="x", padx=10, pady=(0, 4))
                self._button(btn_row, "Use selected", lambda p=provider, v=var, ms=models: self.apply(p, self._model_id(v.get(), [{"id": e["id"]} for e in ms]), "pc")).pack(side="left")
                if rec_phone:
                    self._button(btn_row, "Use phone pick: %s" % rec_phone, lambda p=provider, m=rec_phone: self.apply(p, m, "phone")).pack(side="left", padx=(6, 0))
                if rec_pc:
                    self._button(btn_row, "Use PC pick: %s" % rec_pc, lambda p=provider, m=rec_pc: self.apply(p, m, "pc")).pack(side="left", padx=(6, 0))
            else:
                tk.Label(box, text="No models yet. Connect this account first.", bg=PANEL, fg="#fca5a5",
                         font=("Segoe UI", -9)).pack(anchor="w", padx=10, pady=(0, 4))
            act = tk.Frame(box, bg=PANEL)
            act.pack(fill="x", padx=10, pady=(0, 8))
            if provider == "chatgpt":
                self._button(act, "Sign in with ChatGPT", lambda: self.login("chatgpt")).pack(side="left")
            elif provider == "gemini_cli":
                self._button(act, "Sign in with Google", lambda: self.login("gemini_cli")).pack(side="left")
                self._button(act, "Check accounts", self.refresh).pack(side="left", padx=(6, 0))
            elif provider == "gemini":
                key_var = tk.StringVar(value=str(ai_accounts._profile(self.app.cfg, "gemini").get("api_key") or ""))
                ent = tk.Entry(act, textvariable=key_var, show="\u2022", bg=FIELD, fg=TEXT, insertbackground=TEXT,
                               relief="flat", font=("Segoe UI", -10), width=28)
                ent.pack(side="left", ipady=3)
                self._button(act, "Save Gemini key", lambda v=key_var: self.save_key(v.get())).pack(side="left", padx=(6, 0))
            self.sections[provider] = {"var": var}
        self.msg.config(text="")
        try:
            self.win.lift()
        except Exception:
            pass

    def login(self, provider):
        result = ai_accounts.start_login(provider)
        self.msg.config(text=result.get("message", ""))

    def save_key(self, key):
        result = ai_accounts.save_gemini_key(self.app.cfg, key)
        self.msg.config(text=result.get("message", ""))
        if result.get("ok"):
            problem = self.app.apply_config(self.app.cfg)
            if problem:
                self.msg.config(text=str(problem))
            self.refresh()

    def apply(self, provider, model, surface="pc"):
        result = ai_accounts.switch_model(self.app.cfg, provider, model, surface=surface)
        if not result.get("ok"):
            self.msg.config(text=result.get("message", "Could not switch the model."))
            return
        problem = self.app.apply_config(self.app.cfg)
        if problem:
            self.msg.config(text=str(problem))
            return
        self.msg.config(text=result.get("message", "Saved."))
        try:
            sw = getattr(self.app, "settings_win", None)
            if sw is not None and hasattr(sw, "refresh_provider_fields"):
                sw.refresh_provider_fields()
            jw = getattr(self.app, "jarvis_win", None)
            if jw is not None and hasattr(jw, "_load_settings_vars"):
                jw._load_settings_vars()
        except Exception:
            pass
        self.refresh()
        self.msg.config(text=result.get("message", "Saved."))

    def close(self):
        try:
            if getattr(self.app, "accounts_win", None) is self:
                self.app.accounts_win = None
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass
        owner = self.owner
        if owner is not None:
            try:
                if owner.win.winfo_exists():
                    owner.win.attributes("-topmost", True)
                    owner.win.lift()
            except Exception:
                pass


class SettingsWindow:
    """Edit provider, key, model, hotkeys, safety switches and the pet."""

    def __init__(self, app, first_run=False, note=""):
        self.app = app
        self.first_run = first_run
        cfg = app.cfg
        self.win = tk.Toplevel(app.root)
        self.win.title("Clicker Settings")
        self.win.configure(bg=BG)
        self.win.attributes("-topmost", True)
        try:
            screen_h = self.win.winfo_screenheight()
        except Exception:
            screen_h = 1080
        self.win.geometry("620x%d" % max(520, min(900, screen_h - 80)))
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.label_to_key = {info["label"]: key for key, info in PROVIDERS.items()}
        self.key_to_label = {key: info["label"] for key, info in PROVIDERS.items()}

        tk.Label(self.win, text="Clicker Settings", bg=BG, fg=TEXT,
                 font=("Segoe UI", -20, "bold")).pack(anchor="w", padx=16, pady=(12, 2))
        tk.Label(
            self.win,
            text="Clicker works with no key by default: Clicker Free gives free online chat, and Ollama on this PC "
                 "is free and unlimited for chat and PC tools. You can also sign in to a ChatGPT account or a Google Gemini account with the AI Accounts button, "
                 "or pick Freebuff AI, ChatGPT / OpenAI, Claude / Anthropic, DeepSeek, Google Gemini, OpenRouter, "
                 "or Any AI (OpenAI-compatible) and paste your own key. Images, voices, games and projects need no key.",
            bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=580, justify="left",
        ).pack(anchor="w", padx=16, pady=(0, 4))
        if note:
            tk.Label(self.win, text=note, bg=BG, fg=ERROR, font=("Segoe UI", -10),
                     wraplength=580, justify="left").pack(anchor="w", padx=16, pady=(0, 4))

        footer = tk.Frame(self.win, bg=BG)
        footer.pack(fill="x", padx=16, pady=(4, 10), side="bottom")
        self.error_label = tk.Label(footer, text="", bg=BG, fg=ERROR, font=("Segoe UI", -10),
                                    wraplength=580, justify="left")
        self.error_label.pack(anchor="w", pady=(0, 4))
        buttons = tk.Frame(footer, bg=BG)
        buttons.pack(fill="x")
        tk.Button(buttons, text="Welcome tutorial", command=self.replay_tutorial, bg=PANEL, fg=TEXT,
                  activebackground="#12324d", activeforeground="#e6fbff", relief="flat",
                  bd=0, font=("Segoe UI", -12), padx=14, pady=7, cursor="hand2",
                  highlightthickness=0).pack(side="left")
        tk.Button(buttons, text="AI Accounts", command=self.open_accounts, bg="#0e7490", fg=TEXT,
                  activebackground="#22d3ee", activeforeground="#04121f", relief="flat",
                  bd=0, font=("Segoe UI", -12, "bold"), padx=14, pady=7, cursor="hand2",
                  highlightthickness=0).pack(side="left", padx=(8, 0))
        tk.Button(buttons, text="Save", command=self.save, bg="#0e7490", fg=TEXT,
                  activebackground="#22d3ee", activeforeground="#04121f", relief="flat",
                  bd=0, font=("Segoe UI", -13, "bold"), padx=18, pady=7, cursor="hand2",
                  highlightthickness=0).pack(side="right")
        tk.Button(buttons, text="Cancel", command=self.close, bg=PANEL, fg=TEXT,
                  activebackground="#12324d", activeforeground="#e6fbff", relief="flat",
                  bd=0, font=("Segoe UI", -13), padx=14, pady=7, cursor="hand2",
                  highlightthickness=0).pack(side="right", padx=8)

        body = tk.Frame(self.win, bg=BG)
        body.pack(fill="both", expand=True, padx=(16, 0), pady=2)
        self.form_canvas = tk.Canvas(body, bg=BG, highlightthickness=0, bd=0)
        vbar = tk.Scrollbar(body, orient="vertical", command=self.form_canvas.yview)
        self.form_canvas.configure(yscrollcommand=vbar.set)
        vbar.pack(side="right", fill="y")
        self.form_canvas.pack(side="left", fill="both", expand=True)
        form = tk.Frame(self.form_canvas, bg=BG)
        form_id = self.form_canvas.create_window((0, 0), window=form, anchor="nw")
        form.bind("<Configure>", lambda _e: self.form_canvas.configure(scrollregion=self.form_canvas.bbox("all")))
        self.form_canvas.bind("<Configure>", lambda e: self.form_canvas.itemconfigure(form_id, width=max(200, e.width - 2)))

        def _settings_wheel(event, canvas=self.form_canvas):
            try:
                if not self.win.winfo_exists():
                    return
                if getattr(event, "num", None) == 4:
                    step = -1
                elif getattr(event, "num", None) == 5:
                    step = 1
                else:
                    step = -1 if getattr(event, "delta", 0) > 0 else 1
                canvas.yview_scroll(step, "units")
            except Exception:
                pass
        self.win.bind_all("<MouseWheel>", _settings_wheel, add="+")
        self.win.bind_all("<Button-4>", _settings_wheel, add="+")
        self.win.bind_all("<Button-5>", _settings_wheel, add="+")
        form.columnconfigure(1, weight=1)

        self.provider_var = tk.StringVar(value=self.key_to_label.get(cfg.get("provider"), PROVIDERS["free"]["label"]))
        self.persona_var = tk.StringVar(value=PERSONAS[persona_key(cfg)]["label"])
        self.avatar_var = tk.StringVar(value=avatar_shape(cfg).title())
        self.base_dir_var = tk.StringVar(value=str(cfg.get("base_dir") or ""))
        saved_voice = str(cfg.get("voice") or "auto").strip().lower()
        self.voice_choices = voice_choices(cfg)
        self.voice_var = tk.StringVar(value=self.voice_choices.get(saved_voice, self.voice_choices["auto"]))
        self.accent_var = tk.StringVar(value=theme.palette_label(cfg))
        self.custom_color_var = tk.StringVar(value=cfg.get("accent", "") if str(cfg.get("accent", "")).startswith("#") else "")
        self.new_voice_var = tk.StringVar(value="")
        self.new_voice_base_var = tk.StringVar(value=EDGE_VOICE_CHOICES["auto"])
        self.new_voice_rate_var = tk.StringVar(value="1.0")
        self.new_voice_pitch_var = tk.StringVar(value="0")
        self.key_var = tk.StringVar(value=cfg.get("api_key", ""))
        self.url_var = tk.StringVar(value=cfg.get("base_url", ""))
        self.model_var = tk.StringVar(value=cfg.get("model", ""))
        self.hotkey_var = tk.StringVar(value=cfg.get("hotkey", "ctrl+alt+space"))
        self.voice_hotkey_var = tk.StringVar(value=cfg.get("voice_hotkey", "ctrl+alt+v"))
        self.dictate_var = tk.StringVar(value=cfg.get("dictate_hotkey", "ctrl+alt+d"))
        self.pause_var = tk.StringVar(value=cfg.get("pause_hotkey", "ctrl+alt+p"))
        self.custom_var = tk.StringVar(value=cfg.get("custom_instructions", ""))
        self.speak_var = tk.BooleanVar(value=bool(cfg.get("speak", True)))
        self.wake_var = tk.BooleanVar(value=bool(cfg.get("wake_word", False)))
        self.realtime_var = tk.BooleanVar(value=bool(cfg.get("realtime_voice", False)))
        self.uncensored_var = tk.BooleanVar(value=bool(cfg.get("uncensored", False)))
        self.control_var = tk.BooleanVar(value=bool(cfg.get("allow_control", True)))
        self.files_var = tk.BooleanVar(value=bool(cfg.get("allow_files", True)))
        self.commands_var = tk.BooleanVar(value=bool(cfg.get("allow_commands", True)))
        self.ask_cmd_var = tk.BooleanVar(value=bool(cfg.get("ask_commands", True)))
        self.pet_var = tk.BooleanVar(value=bool(cfg.get("show_pet", True)))
        self.mode_labels = {modes.MODE_LABELS[key].split(" (")[0]: key for key in modes.MODES}
        self.speed_labels = {modes.SPEED_LABELS[key].split(" (")[0]: key for key in modes.SPEEDS}
        self.action_mode_var = tk.StringVar(value=next(label for label, key in self.mode_labels.items()
                                                       if key == modes.current_mode(cfg)))
        self.action_speed_var = tk.StringVar(value=next(label for label, key in self.speed_labels.items()
                                                        if key == modes.current_speed(cfg)))
        self.safety_gate_var = tk.BooleanVar(value=bool(cfg.get("safety_gate", True)))

        row = 0
        self._label(form, "Provider", row)
        menu = tk.OptionMenu(form, self.provider_var, *self.key_to_label.values(), command=self.provider_changed)
        self._style(menu, bg=PANEL)
        menu.grid(row=row, column=1, sticky="ew", pady=3, padx=6)
        row += 1

        self.hint = tk.Label(form, text="", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10),
                             wraplength=430, justify="left", anchor="w")
        self.hint.grid(row=row, column=1, sticky="w", padx=6)
        self.key_link = tk.Button(self.hint, text="Open key page", command=self.open_key_page,
                                  bg=PANEL, fg=TEXT, activebackground="#22d3ee",
                                  activeforeground="#04121f", relief="flat", bd=0,
                                  font=("Segoe UI", -10), padx=8, pady=2, cursor="hand2",
                                  highlightthickness=0)
        row += 1

        self.key_entry = self._entry(form, "API key", row, self.key_var, show="\u2022")
        row += 1
        self._entry(form, "API address", row, self.url_var)
        row += 1
        self._entry(form, "Model", row, self.model_var)
        row += 1
        self._label(form, "Assistant", row)
        persona_menu = tk.OptionMenu(form, self.persona_var, *[info["label"] for info in PERSONAS.values()])
        self._style(persona_menu, bg=PANEL)
        persona_menu.grid(row=row, column=1, sticky="ew", pady=3, padx=6)
        row += 1
        self._label(form, "Avatar", row)
        avatar_menu = tk.OptionMenu(form, self.avatar_var, *[s.title() for s in AVATAR_SHAPES])
        self._style(avatar_menu, bg=PANEL)
        avatar_menu.grid(row=row, column=1, sticky="ew", pady=3, padx=6)
        row += 1
        self._label(form, "Voice", row)
        self.voice_menu = tk.OptionMenu(form, self.voice_var, *self.voice_choices.values())
        self._style(self.voice_menu, bg=PANEL)
        self.voice_menu.grid(row=row, column=1, sticky="ew", pady=3, padx=6)
        row += 1
        self._label(form, "New voice", row)
        nv = tk.Frame(form, bg=BG)
        nv.grid(row=row, column=1, sticky="ew", padx=6, pady=2)
        tk.Entry(nv, textvariable=self.new_voice_var, bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=("Segoe UI", -11)).pack(side="left", fill="x", expand=True, ipady=3)
        tk.Button(nv, text="Add voice", command=self.add_custom_voice_click, bg=PANEL, fg=TEXT,
                  activebackground="#22d3ee", activeforeground=BG, relief="flat", bd=0,
                  font=("Segoe UI", -10, "bold"), padx=8, pady=3, cursor="hand2").pack(side="left", padx=(6, 0))
        row += 1
        self._label(form, "Voice style", row)
        vs = tk.Frame(form, bg=BG)
        vs.grid(row=row, column=1, sticky="ew", padx=6, pady=2)
        base_menu = tk.OptionMenu(vs, self.new_voice_base_var, *EDGE_VOICE_CHOICES.values())
        self._style(base_menu, bg=PANEL)
        base_menu.configure(font=("Segoe UI", -9))
        base_menu.pack(side="left", fill="x", expand=True)
        tk.Label(vs, text="Speed", bg=BG, fg="#9fd8ea", font=("Segoe UI", -9)).pack(side="left", padx=(6, 2))
        tk.Entry(vs, textvariable=self.new_voice_rate_var, width=4, bg=FIELD, fg=TEXT, relief="flat").pack(side="left")
        tk.Label(vs, text="Pitch", bg=BG, fg="#9fd8ea", font=("Segoe UI", -9)).pack(side="left", padx=(6, 2))
        tk.Entry(vs, textvariable=self.new_voice_pitch_var, width=4, bg=FIELD, fg=TEXT, relief="flat").pack(side="left")
        row += 1
        self._label(form, "Color", row)
        self.accent_menu = tk.OptionMenu(form, self.accent_var, *theme.choices(cfg).values())
        self._style(self.accent_menu, bg=PANEL)
        self.accent_menu.grid(row=row, column=1, sticky="ew", pady=3, padx=6)
        row += 1
        self._entry(form, "Own color (#hex)", row, self.custom_color_var)
        row += 1
        self._entry(form, "Ask hotkey", row, self.hotkey_var)
        row += 1
        self._entry(form, "Voice hotkey", row, self.voice_hotkey_var)
        row += 1
        self._entry(form, "Dictate hotkey", row, self.dictate_var)
        row += 1
        self._entry(form, "Pause hotkey", row, self.pause_var)
        row += 1
        self._entry(form, "Custom rules", row, self.custom_var)
        row += 1
        self._label(form, "Clicker folder", row)
        fd = tk.Frame(form, bg=BG)
        fd.grid(row=row, column=1, sticky="ew", padx=6, pady=2)
        tk.Entry(fd, textvariable=self.base_dir_var, bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=("Segoe UI", -11)).pack(side="left", fill="x", expand=True, ipady=3)
        tk.Button(fd, text="Browse", command=self.browse_base_dir, bg=PANEL, fg=TEXT,
                  activebackground="#22d3ee", activeforeground=BG, relief="flat", bd=0,
                  font=("Segoe UI", -10, "bold"), padx=8, pady=3, cursor="hand2").pack(side="left", padx=(6, 0))
        row += 1
        self._label(form, "Action mode", row)
        mode_menu = tk.OptionMenu(form, self.action_mode_var, *self.mode_labels.keys())
        self._style(mode_menu, bg=PANEL)
        mode_menu.config(width=16, anchor="w", font=("Segoe UI", -11))
        mode_menu.grid(row=row, column=1, sticky="w", padx=6, pady=2)
        row += 1
        tk.Label(form, text="Drive acts with the real mouse and keyboard. Guide explains and points only. "
                            "Dry-run plans and never acts. Background tries Windows accessibility clicks and text without moving the pointer.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -9), wraplength=430, justify="left",
                 anchor="w").grid(row=row, column=1, sticky="w", padx=6)
        row += 1

        self._label(form, "Action speed", row)
        speed_menu = tk.OptionMenu(form, self.action_speed_var, *self.speed_labels.keys())
        self._style(speed_menu, bg=PANEL)
        speed_menu.config(width=16, anchor="w", font=("Segoe UI", -11))
        speed_menu.grid(row=row, column=1, sticky="w", padx=6, pady=2)
        row += 1
        tk.Label(form, text="Deliberate waits longer between actions so you can follow. Balanced is normal. Fast starts right away.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -9), wraplength=430, justify="left",
                 anchor="w").grid(row=row, column=1, sticky="w", padx=6)
        row += 1

        self._label(form, "Safety gate", row)
        tk.Checkbutton(form, text="Ask before risky actions (recommended)", variable=self.safety_gate_var, bg=BG, fg=TEXT,
                       selectcolor=PANEL, activebackground=BG, activeforeground=TEXT,
                       font=("Segoe UI", -11), anchor="w", highlightthickness=0).grid(row=row, column=1, sticky="w", padx=6, pady=2)
        row += 1
        tk.Label(form, text="The safety gate asks before Clicker sends mail, deletes files, runs commands, opens payment pages or types credentials.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -9), wraplength=430, justify="left",
                 anchor="w").grid(row=row, column=1, sticky="w", padx=6)
        row += 1

        checks = [
            ("Read answers out loud", self.speak_var),
            ("Say \"Hey Clicker\" to start talking (wake word)", self.wake_var),
            ("Real-time voice mode (talk over Jarvis, say stop to stop)", self.realtime_var),
            ("Uncensored mode (fewer refusals, mature themes, strong language)", self.uncensored_var),
            ("Show the desktop pet beside the mouse", self.pet_var),
            ("Let Clicker use the mouse and keyboard", self.control_var),
            ("Let Clicker read and write files", self.files_var),
            ("Let Clicker run PowerShell commands", self.commands_var),
            ("Ask me before Clicker runs a command", self.ask_cmd_var),
        ]
        for text, var in checks:
            self._label(form, "", row)
            tk.Checkbutton(form, text=text, variable=var, bg=BG, fg=TEXT, selectcolor=PANEL,
                           activebackground=BG, activeforeground=TEXT, font=("Segoe UI", -11),
                           anchor="w", highlightthickness=0).grid(row=row, column=1, sticky="w", pady=1, padx=6)
            row += 1
        self._label(form, "", row)
        tk.Label(form, text="Real-time voice keeps listening so you can talk over Jarvis. Clear actions like open, click or type start before you finish; say stop to stop speech and the task. "
                            "It uses your existing voice input (Gemini key or offline Whisper) and screen tools. "
                            "Uncensored mode lets Clicker speak freely for an adult. Gemini still has Google filters.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -9), wraplength=430, justify="left",
                 anchor="w").grid(row=row, column=1, sticky="w", padx=6, pady=2)
        row += 1

        self.provider_changed(self.provider_var.get())
        self.win.update_idletasks()
        try:
            self.win.focus_force()
        except Exception:
            pass

    def _label(self, parent, text, row):
        tk.Label(parent, text=text, bg=BG, fg="#9fd8ea", font=("Segoe UI", -12),
                 anchor="w").grid(row=row, column=0, sticky="w", pady=3)

    def _entry(self, parent, label, row, var, show=None):
        self._label(parent, label, row)
        entry = tk.Entry(parent, textvariable=var, bg=FIELD, fg=TEXT, insertbackground=TEXT,
                         relief="flat", font=("Segoe UI", -12), highlightthickness=0)
        if show:
            entry.config(show=show)
        entry.grid(row=row, column=1, sticky="ew", pady=3, padx=6, ipady=4)
        return entry

    def _style(self, widget, bg):
        widget.config(bg=bg, fg=TEXT, activebackground="#12324d", activeforeground=TEXT,
                      relief="flat", bd=0, highlightthickness=0, font=("Segoe UI", -12))
        widget["menu"].config(bg=PANEL, fg=TEXT, activebackground="#22d3ee",
                              activeforeground="#04121f", font=("Segoe UI", -11))
        return widget

    def browse_base_dir(self):
        start = self.base_dir_var.get().strip() or os.path.join(os.path.expanduser("~"), "Documents")
        chosen = filedialog.askdirectory(parent=self.win, initialdir=start if os.path.isdir(start) else None,
                                         title="Pick the Clicker folder for games, designs, projects, art and pictures")
        if chosen:
            self.base_dir_var.set(chosen)

    def add_custom_voice_click(self):
        """Save a new voice style from the Settings window and select it."""
        name = self.new_voice_var.get().strip()
        if not name:
            self.error("Give your new voice a name first.")
            return
        base_key = next((k for k, v in EDGE_VOICE_CHOICES.items() if v == self.new_voice_base_var.get()), "auto")
        cfg = self.app.cfg
        try:
            key, label = add_custom_voice(cfg, name, base_key, self.new_voice_rate_var.get(), self.new_voice_pitch_var.get())
            save_config(cfg)
        except Exception as exc:
            self.error("Could not save voice: %s" % exc)
            return
        self.app.cfg = cfg
        self.voice_choices = voice_choices(cfg)
        menu = self.voice_menu["menu"]
        menu.delete(0, "end")
        for choice_label in self.voice_choices.values():
            menu.add_command(label=choice_label, command=tk._setit(self.voice_var, choice_label))
        self.voice_var.set(label)
        self.new_voice_var.set("")
        self.error("")

    def open_accounts(self):
        existing = getattr(self.app, "accounts_win", None)
        if existing is not None:
            try:
                existing.win.lift()
                existing.win.focus_force()
                return
            except Exception:
                self.app.accounts_win = None
        try:
            self.win.attributes("-topmost", False)
        except Exception:
            pass
        AccountsWindow(self.app, owner=self)

    def refresh_provider_fields(self):
        cfg = self.app.cfg
        self.provider_var.set(self.key_to_label.get(cfg.get("provider"), PROVIDERS["free"]["label"]))
        self.key_var.set(cfg.get("api_key", ""))
        self.url_var.set(cfg.get("base_url", ""))
        self.model_var.set(cfg.get("model", ""))
        self.provider_changed()
        self.error("")

    def provider_changed(self, _label=None):
        key = self.label_to_key.get(self.provider_var.get(), "free")
        info = PROVIDERS[key]
        cfg = self.app.cfg
        saved = ai_accounts._profile(cfg, key) if key in ("chatgpt", "gemini_cli", "gemini") else {}
        self.url_var.set(saved.get("base_url") or info["base_url"] if key not in ("chatgpt", "gemini_cli") else "")
        self.model_var.set(saved.get("model") or info["model"])
        if key in ("chatgpt", "gemini_cli"):
            self.key_var.set("")
        elif saved.get("api_key"):
            self.key_var.set(saved.get("api_key"))
        elif str(cfg.get("provider") or "") != key:
            self.key_var.set("")
        if info["needs_key"]:
            hint = info.get("key_hint") or "Get a key"
            note = (" " + info["note"]) if info.get("note") else ""
            self.hint.config(text="%s: %s%s" % (hint, info["key_url"], note))
            self.key_link.pack(side="left")
        else:
            if key == "chatgpt":
                self.hint.config(text="Use your ChatGPT account through Codex CLI. Press AI Accounts to sign in with ChatGPT, "
                                       "check the account, and pick a good model for your PC or phone. No API key is needed.")
            elif key == "gemini_cli":
                self.hint.config(text="Use your Google account through the official Antigravity CLI (agy) or Gemini CLI. Press AI Accounts to sign in with Google, "
                                       "check the account, and pick a good model for your PC or phone. No API key is needed.")
            elif key == "free":
                self.hint.config(text="No key is needed. Clicker Free uses a free online AI service (about one reply every 45 seconds when busy). "
                                       "For unlimited free chats with PC tools, pick Ollama on this PC. Voice input needs Gemini.")
            elif key == "ollama_uncensored":
                self.hint.config(text="No key is needed. Install Ollama 0.40.5 or newer, then run: "
                                       "ollama pull abliterant/qwen3.5-rana:9b (about 6.5 GB). This free local abliterated "
                                       "model sees the screen and uses PC tools. Voice input still needs Gemini.")
                self.uncensored_var.set(True)
            elif key == "custom":
                self.hint.config(text="Use any AI with an OpenAI-compatible API. Add its base URL (often ending in /v1) "
                                       "and model name, plus a key if the service needs one. PC tools work only if that model supports them.")
            else:
                self.hint.config(text="No key is needed. Start Ollama first, then ask. Voice input needs Gemini.")
            self.key_link.pack_forget()
        if key in ("gemini_cli", "chatgpt"):
            self.key_link.pack_forget()

    def open_key_page(self):
        key = self.label_to_key.get(self.provider_var.get(), "free")
        url = PROVIDERS[key].get("key_url")
        if url:
            webbrowser.open(url)

    def error(self, text):
        self.error_label.config(text=text)

    def save(self):
        key = self.label_to_key.get(self.provider_var.get(), "free")
        info = PROVIDERS[key]
        cfg = dict(self.app.cfg)
        own_color = theme.normalize_key(self.custom_color_var.get()) if self.custom_color_var.get().strip() else ""
        if self.custom_color_var.get().strip() and not own_color:
            self.error("Use a color like #ff8800, or clear the own color box.")
            return
        chosen_accent = own_color or theme.PALETTE_LABELS.get(self.accent_var.get(), theme.DEFAULT)
        chosen_voice = voice_key_for_label(cfg, self.voice_var.get())
        ai_accounts.remember_profile(cfg, cfg.get("provider"), api_key=cfg.get("api_key", ""),
                                     base_url=cfg.get("base_url", ""), model=cfg.get("model", ""))
        cfg.update({
            "provider": key,
            "api_key": "" if key in ("chatgpt", "gemini_cli") else self.key_var.get().strip(),
            "base_url": "" if key in ("chatgpt", "gemini_cli") else self.url_var.get().strip(),
            "model": self.model_var.get().strip(),
            "hotkey": (self.hotkey_var.get().strip().lower() or "ctrl+alt+space"),
            "voice_hotkey": self.voice_hotkey_var.get().strip().lower(),
            "dictate_hotkey": self.dictate_var.get().strip().lower(),
            "pause_hotkey": self.pause_var.get().strip().lower(),
            "persona": PERSONA_LABELS.get(self.persona_var.get(), "jarvis"),
            "voice": chosen_voice,
            "accent": chosen_accent,
            "custom_instructions": self.custom_var.get().strip(),
            "speak": bool(self.speak_var.get()),
            "wake_word": bool(self.wake_var.get()),
            "realtime_voice": bool(self.realtime_var.get()),
            "uncensored": bool(self.uncensored_var.get()),
            "allow_control": bool(self.control_var.get()),
            "allow_files": bool(self.files_var.get()),
            "allow_commands": bool(self.commands_var.get()),
            "ask_commands": bool(self.ask_cmd_var.get()),
            "show_pet": bool(self.pet_var.get()),
            "action_mode": self.mode_labels.get(self.action_mode_var.get(), "drive"),
            "action_speed": self.speed_labels.get(self.action_speed_var.get(), "balanced"),
            "safety_gate": bool(self.safety_gate_var.get()),
            "avatar": (self.avatar_var.get().strip().lower() if self.avatar_var.get().strip().lower() in AVATAR_SHAPES else "orb"),
            "base_dir": os.path.expanduser(self.base_dir_var.get().strip()),
        })
        if cfg["base_dir"] and os.path.isfile(cfg["base_dir"]):
            self.error("The Clicker folder path is a file. Pick a folder instead.")
            return
        if not cfg["base_url"] and key not in ("chatgpt", "gemini_cli"):
            self.error("Add the API address.")
            return
        if not cfg["model"]:
            self.error("Add a model name.")
            return
        ai_accounts.remember_profile(cfg, key, api_key=cfg.get("api_key", ""),
                                     base_url=cfg.get("base_url", ""), model=cfg.get("model", ""))
        if info["needs_key"] and not cfg["api_key"]:
            self.error(info.get("key_error") or "Paste your API key first.")
            return
        try:
            parse_hotkey(cfg["hotkey"])
        except ValueError as exc:
            self.error(str(exc))
            return
        for field, label in (("voice_hotkey", "Voice hotkey"), ("dictate_hotkey", "Dictate hotkey"), ("pause_hotkey", "Pause hotkey")):
            if cfg[field]:
                try:
                    parse_hotkey(cfg[field])
                except ValueError as exc:
                    self.error(label + ": " + str(exc))
                    return
        problem = self.app.apply_config(cfg)
        if problem:
            self.error(problem)
            return
        first = self.first_run
        self.app._replay_tutorial = bool(getattr(self, "replay", False))
        self.close()
        self.app.after_settings_saved(first)

    def replay_tutorial(self):
        """Save the settings and run the welcome chat again."""
        self.replay = True
        self.save()

    def close(self):
        self.app.settings_win = None
        try:
            self.win.unbind_all("<MouseWheel>")
            self.win.unbind_all("<Button-4>")
            self.win.unbind_all("<Button-5>")
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass
        hook = getattr(self.app, "_maybe_show_first_phone_link", None)
        if hook is not None:
            try:
                self.app.root.after(250, hook)
            except Exception:
                pass


def phone_link_info(app):
    """Return the current phone link, code and a text block with both (for copy and show)."""
    phone = getattr(app, "phone", None)
    link = ""
    code = ""
    if phone is not None:
        link = getattr(phone, "secure_url", "") or getattr(phone, "url", "") or ""
        code = str(getattr(phone, "code", "") or "")
    if link and not code:
        try:
            query = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
            code = (query.get("code") or [""])[0]
        except Exception:
            code = ""
    both = ""
    if link:
        both = "Clicker phone link: %s\nCode: %s" % (link, code or "(none)")
    install = install_link(link, code) if link else ""
    apk_ready = bool(apk_path())
    if both and install and apk_ready:
        both += "\nInstall the Android app: %s" % install
    return {"on": bool(link), "link": link, "code": code, "both": both,
            "install": install, "apk": apk_ready}


class PhoneLinkWindow:
    """Small window that shows and copies the phone link and code (Clicker.exe has no console)."""

    def __init__(self, app, copy=True):
        self.app = app
        self.info = phone_link_info(app)
        self.win = tk.Toplevel(app.root)
        self.win.title("Clicker on your phone")
        self.win.configure(bg=BG)
        self.win.attributes("-topmost", True)
        self.win.geometry("1040x600")
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.status_var = tk.StringVar(value="")
        tk.Label(self.win, text="Use Clicker on your phone", bg=BG, fg=TEXT,
                 font=("Segoe UI", -20, "bold")).pack(anchor="w", padx=18, pady=(16, 4))
        if not self.info["on"]:
            tk.Label(self.win, text="Phone remote is off. Turn the phone port on in Settings, then open this again from the Clicker tray icon.",
                     bg=BG, fg=ERROR, font=("Segoe UI", -11), wraplength=620, justify="left").pack(anchor="w", padx=18, pady=8)
        else:
            tk.Label(self.win, text="Open this link on your phone on the same Wi-Fi. The code is already inside the link. "
                                    "For mobile data anywhere, tap Start anywhere link below and open that link on your phone. "
                                    "If Chrome warns about the certificate, tap Advanced, then Continue. "
                                    "On iPhone or iPad, scan the phone QR code with the camera, open the link in Safari, "
                                    "then tap Share > Add to Home Screen. On Android, scan the Android app QR code to "
                                    "download and install Clicker.apk, or use the phone QR code for the web app.",
                     bg=BG, fg=MUTED, font=("Segoe UI", -10), wraplength=620, justify="left").pack(anchor="w", padx=18, pady=(0, 10))
            tk.Label(self.win, text="Phone link", bg=BG, fg=TEXT, font=("Segoe UI", -10, "bold")).pack(anchor="w", padx=18)
            tk.Label(self.win, text=self.info["link"], bg=PANEL, fg=TEXT, font=("Consolas", -10),
                     wraplength=620, justify="left", anchor="w", padx=8, pady=6).pack(anchor="w", fill="x", padx=18, pady=(2, 8))
            tk.Button(self.win, text="Copy link", command=self.copy_link, bg=ACCENT_DARK, fg="#ffffff",
                      activebackground=ACCENT, activeforeground=BG, relief="flat", padx=12, pady=4,
                      font=("Segoe UI", -10, "bold"), cursor="hand2").pack(anchor="w", padx=18)
            self.anywhere_var = tk.StringVar(value="")
            self.anywhere_status = tk.StringVar(value="")
            aw = tk.Frame(self.win, bg=BG)
            aw.pack(anchor="w", fill="x", padx=18, pady=(10, 0))
            tk.Label(aw, text="Anywhere link (works on mobile data, not only Wi-Fi)", bg=BG, fg=TEXT,
                     font=("Segoe UI", -10, "bold")).pack(anchor="w")
            tk.Label(aw, textvariable=self.anywhere_var, bg=PANEL, fg=TEXT, font=("Consolas", -9),
                     wraplength=620, justify="left", anchor="w", padx=6, pady=4).pack(anchor="w", fill="x", pady=(2, 4))
            aw_btns = tk.Frame(aw, bg=BG)
            aw_btns.pack(anchor="w")
            for text, command in (("Start anywhere link", self.start_anywhere), ("Copy anywhere link", self.copy_anywhere),
                                  ("Stop anywhere link", self.stop_anywhere)):
                tk.Button(aw_btns, text=text, command=command, bg=PANEL, fg=TEXT, activebackground=ACCENT_DARK,
                          activeforeground="#ffffff", relief="flat", padx=8, pady=3,
                          font=("Segoe UI", -9, "bold"), cursor="hand2").pack(side="left", padx=(0, 6))
            tk.Label(aw, textvariable=self.anywhere_status, bg=BG, fg=GOLD, font=("Segoe UI", -9),
                     wraplength=620, justify="left").pack(anchor="w", pady=(3, 0))
            tk.Label(self.win, text="Code", bg=BG, fg=TEXT, font=("Segoe UI", -10, "bold")).pack(anchor="w", padx=18, pady=(12, 0))
            tk.Label(self.win, text=self.info["code"] or "(none)", bg=BG, fg=ACCENT,
                     font=("Consolas", -28, "bold")).pack(anchor="w", padx=18)
            row = tk.Frame(self.win, bg=BG)
            row.pack(anchor="w", padx=18, pady=12)
            button_list = [("Copy code", self.copy_code), ("Copy link and code", self.copy_all)]
            if self.info.get("apk") and self.info.get("install"):
                button_list.append(("Copy app link", self.copy_install))
            button_list.append(("Close", self.close))
            for text, command in button_list:
                tk.Button(row, text=text, command=command, bg=PANEL, fg=TEXT, activebackground=ACCENT_DARK,
                          activeforeground="#ffffff", relief="flat", padx=12, pady=5,
                          font=("Segoe UI", -10, "bold"), cursor="hand2").pack(side="left", padx=(0, 8))
            self.qr_photo = None
            self.qr_photos = []
            side = tk.Frame(self.win, bg=BG)
            side.place(relx=1.0, x=-14, y=42, anchor="ne")
            qr_row = tk.Frame(side, bg=BG)
            qr_row.pack()
            for data, title, caption in (
                (qr_png(self.info["link"], box_size=3), "Clicker web app for iPhone and Android", "iPhone: Safari > Share > Add to Home Screen"),
                (qr_png(self.info["install"], box_size=3) if self.info.get("install") else b"", "Android app (Clicker.apk)", "Downloads and installs the app"),
            ):
                if not data:
                    continue
                box = tk.Frame(qr_row, bg=BG)
                box.pack(side="left", padx=5)
                tk.Label(box, text=title, bg=BG, fg=TEXT, font=("Segoe UI", -9, "bold"),
                         wraplength=150, justify="center").pack()
                photo = tk.PhotoImage(data=base64.b64encode(data).decode("ascii"))
                self.qr_photos.append(photo)
                if self.qr_photo is None:
                    self.qr_photo = photo
                tk.Label(box, image=photo, bg="white", bd=0).pack(pady=4)
                tk.Label(box, text=caption, bg=BG, fg=MUTED, font=("Segoe UI", -8),
                         wraplength=150, justify="center").pack()
            tk.Label(self.win, textvariable=self.status_var, bg=BG, fg=GOLD,
                     font=("Segoe UI", -10)).pack(anchor="w", padx=18, pady=(10, 0))
            tk.Label(self.win, text="You can open this window again any time from the Clicker tray icon: Show phone link and code.",
                     bg=BG, fg=MUTED, font=("Segoe UI", -9), wraplength=640, justify="left").pack(anchor="w", padx=18, pady=(10, 0))
        if self.info["on"]:
            self.refresh_anywhere()
            try:
                from . import anywhere as anywhere_mod
                if anywhere_mod.get_status().get("status") == "starting":
                    self.win.after(1000, self._poll_anywhere)
            except Exception:
                pass
        if copy and self.info["on"]:
            self.copy_all()

    def refresh_anywhere(self):
        """Show the current anywhere link in the phone window."""
        try:
            from . import anywhere as anywhere_mod
            st = anywhere_mod.get_status()
            url = anywhere_mod.public_url(self.info.get("code", ""))
            self.anywhere_var.set(url or "")
            if st.get("status") == "running" and url:
                self.anywhere_status.set("Ready. Open this link on your phone from anywhere, even on mobile data. It can take a few seconds to start working.")
            elif st.get("status") == "starting":
                self.anywhere_status.set(st.get("detail") or "Starting the anywhere link...")
            elif st.get("status") == "error":
                self.anywhere_status.set("Problem: %s" % (st.get("error") or "Could not start the anywhere link."))
            else:
                self.anywhere_status.set("Tap Start anywhere link. First time gets a free helper (about 60 MB).")
        except Exception as exc:
            self.anywhere_status.set("Problem: %s" % str(exc)[:120])

    def _poll_anywhere(self):
        self.refresh_anywhere()
        try:
            from . import anywhere as anywhere_mod
            if anywhere_mod.get_status().get("status") == "starting":
                self.win.after(1000, self._poll_anywhere)
        except Exception:
            pass

    def start_anywhere(self):
        phone = getattr(self.app, "phone", None)
        port = getattr(phone, "port", 0) if phone is not None else 0
        try:
            from . import anywhere as anywhere_mod
            anywhere_mod.start_tunnel(port)
            self.anywhere_status.set("Starting the anywhere link... First time gets a free helper (about 60 MB).")
            self.win.after(1000, self._poll_anywhere)
        except Exception as exc:
            self.anywhere_status.set("Problem: %s" % str(exc)[:120])

    def copy_anywhere(self):
        text = self.anywhere_var.get().strip()
        if not text:
            self.anywhere_status.set("Start the anywhere link first.")
            return
        self._copy(text)
        self.anywhere_status.set("Anywhere link copied. Open it on your phone from anywhere.")

    def stop_anywhere(self):
        try:
            from . import anywhere as anywhere_mod
            anywhere_mod.stop_tunnel()
        except Exception:
            pass
        self.refresh_anywhere()

    def _copy(self, text):
        try:
            self.win.clipboard_clear()
            self.win.clipboard_append(text)
            self.win.update()
        except Exception:
            pass
        try:
            self.app.last_phone_clipboard = text
        except Exception:
            pass

    def copy_link(self):
        self._copy(self.info["link"])
        self.status_var.set("Link copied.")

    def copy_code(self):
        self._copy(self.info["code"])
        self.status_var.set("Code copied.")

    def copy_all(self):
        self._copy(self.info["both"])
        self.status_var.set("Link and code copied. Paste them anywhere.")

    def copy_install(self):
        self._copy(self.info.get("install", ""))
        self.status_var.set("App download link copied. Open it on your Android phone.")

    def close(self):
        try:
            self.app.phone_win = None
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass


class _Hooks:
    """Bridge between the agent worker thread and the app."""

    def __init__(self, app):
        self.app = app
        self.store = getattr(app, "store", None) or memory.get_store()

    def cancelled(self):
        return self.app.cancel_event.is_set()

    def capture(self):
        return capture_jpeg(int(self.app.cfg.get("max_image_width", 1280)))

    def hide_ui(self):
        self.app.ui(self.app.hide_for_action)

    def paused(self):
        return self.app.pause_event.is_set()

    def annotate(self, marks):
        self.app.ui(lambda m=marks: self.app.show_marks(m))

    def status(self, text):
        self.app.ui(lambda t=text: self.app.show_status(t))

    def on_text(self, text):
        """Live text from the model while it is being written (called from the worker thread)."""
        text = str(text or "")
        try:
            self.app.post(lambda t=text: self.app.stream_text(t))
        except Exception:
            pass

    def narrate(self, text):
        text = (text or "").strip()
        if not text:
            return
        print("Clicker:", text)
        self.app.post(lambda: self.app.set_pet("working"))
        self.app.post(lambda t=text: self.app.livebar.show(t))
        if hasattr(self.app, "speak_narration"):
            # Check and queue narration on the main thread, in order after streaming text.
            try:
                self.app.post(lambda t=text: self.app.speak_narration(t))
            except Exception:
                pass
            return
        if self.app.cfg.get("speak", True):
            edge_id, vrate, vpitch = voice_settings(self.app.cfg)
            extra = {"pitch": vpitch} if vpitch else {}
            self.app.speaker.speak(text, vrate, prefer=voice_prefer(self.app.cfg),
                                   edge_voice=edge_id, **extra)

    def confirm(self, message):
        def ask():
            parent = self.app.bar.win if self.app.bar.visible else self.app.root
            return bool(messagebox.askyesno("Clicker asks", message, parent=parent))
        return bool(self.app.ui(ask))


def _record_turn(app, question, text, kind, routine_id=None):
    """Save one finished reply, count one talk, and wake a phone that is waiting for it."""
    app.last_answer = text
    app._notify_remote(text)
    app.history.append({"role": "user", "content": question})
    app.history.append({"role": "assistant", "content": text})
    app.history = app.history[-20:]
    try:
        app.store.add_history(question, text, kind=kind)
        if routine_id:
            app.store.record_reminder_result(routine_id, text)
        app.store.bump_talks()
    except Exception:
        traceback.print_exc()


class ClickerApp:
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.q = queue.Queue()
        self.busy = False
        self.closed_by_user = False
        self.restore_bar = True
        self.cancel_event = threading.Event()
        self.history = []
        self.last_answer = ""
        self._hotkey_error = None
        self._speech_gen = 0
        self.wake_listener = None
        self.realtime_voice = None
        self._realtime_queue = []
        self._last_spoken_text = ""
        self.hotkeys = []
        self.hotkey_thread = None
        self.settings_win = None
        self.panel_win = None
        self.jarvis_win = None
        self.mini_jarvis = None
        self._stream_text = ""
        self._early_spoken = ""
        self._early_token = 0
        self._speech_queue = []
        self._speech_epoch = 0
        self._speech_running = False
        self.tray_icon = None
        self.bridge = None
        self.phone = None
        self.phone_win = None
        self._phone_intro_pending = False
        self.store = memory.get_store()
        self.tutorial_step = None
        self._replay_tutorial = False
        self._tutorial_wake_turned = False
        self._mission_id = ""
        self._mission_errors = 0
        self._workflow_id = ""
        self._workflow_errors = 0
        self._workflow_cursor = 0
        self._routine_queue = []
        self._remote_waiter = None
        self._reply_speaker = None
        self.dictate_target = 0
        theme.set_accent(self.cfg)
        overlay_mod.apply_theme(theme.palette())
        panel_mod.apply_theme(theme.palette())
        self.overlay = Overlay(root)
        self.overlay.speaker = persona_name(self.cfg)
        self.livebar = LiveBar(root)
        self.livebar.speaker = persona_name(self.cfg)
        self.pause_event = threading.Event()
        self.pet = DesktopPet(root, enabled=bool(self.cfg.get("show_pet", True)))
        self.pet.set_shape(avatar_shape(self.cfg))
        self.recorder = Recorder()
        self.speaker = Speaker()
        self.bar = InputBar(self)
        try:
            import base64
            import io
            from . import phone as phone_mod
            data = phone_mod.icon_png(64)
            if data:
                self._icon_photo = tk.PhotoImage(data=base64.b64encode(data).decode("ascii"))
                root.iconphoto(True, self._icon_photo)
        except Exception:
            pass
        self.root.after(40, self.poll)

    # --- threading helpers ---
    def post(self, fn):
        self.q.put(fn)

    def poll(self):
        try:
            while True:
                fn = self.q.get_nowait()
                try:
                    fn()
                except Exception:
                    traceback.print_exc()
        except queue.Empty:
            pass
        self.root.after(40, self.poll)

    def ui(self, fn, timeout=10.0):
        """Run fn on the Tk main thread and wait for its result."""
        if threading.current_thread() is threading.main_thread():
            return fn()
        done = threading.Event()
        box = {}
        def runner():
            try:
                box["value"] = fn()
            except Exception as exc:
                box["error"] = exc
            finally:
                done.set()
        self.post(runner)
        done.wait(timeout=timeout)
        if "error" in box:
            raise box["error"]
        return box.get("value")

    def run_bg(self, work, on_ok, on_err=None):
        def runner():
            try:
                result = work()
            except Exception as exc:
                message = str(exc) or exc.__class__.__name__
                if on_err:
                    self.post(lambda m=message: on_err(m))
                else:
                    self.post(lambda m=message: self.bar.set_error("Problem: " + m))
            else:
                self.post(lambda r=result: on_ok(r))

        threading.Thread(target=runner, daemon=True).start()

    # --- startup ---
    def start(self):
        print("Clicker is running. Version %s" % __import__("clicker").__version__)
        print("Press %s to open the ask bar." % self.cfg["hotkey"])
        if self.cfg.get("voice_hotkey"):
            print("Press %s to start or stop talking." % self.cfg["voice_hotkey"])
        if self.cfg.get("dictate_hotkey"):
            print("Press %s to dictate text into any app." % self.cfg["dictate_hotkey"])
        if self.cfg.get("pause_hotkey"):
            print("While Clicker works, press %s to pause and continue." % self.cfg["pause_hotkey"])
        if self.cfg.get("wake_word"):
            print("Wake word is on. Say \"Hey Clicker\" to talk.")
        print("Settings: %s" % config_path())
        print("Memory:   %s" % memory.memory_path())
        print("Close this window to quit.")
        self.restart_hotkeys()
        self.restart_wake_listener()
        self._start_esc_watcher()
        self.bridge = LocalBridge(self)
        self.bridge.start()
        try:
            phone_port = int(self.cfg.get("phone_port", 8765) or 0)
        except (TypeError, ValueError):
            phone_port = 8765
        if phone_port > 0:
            code = (self.cfg.get("phone_code") or "").strip().upper() or make_code()
            if code != self.cfg.get("phone_code"):
                self.cfg["phone_code"] = code
                try:
                    save_config(self.cfg)
                except OSError:
                    pass
            try:
                phone_https = int(self.cfg.get("phone_https_port", 8766) or 0)
            except (TypeError, ValueError):
                phone_https = 8766
            self.phone = PhoneServer(self, port=phone_port, code=code, https_port=phone_https)
            self.phone.start()
            if self.cfg.get("anywhere", True):
                try:
                    from . import anywhere as anywhere_mod
                    if anywhere_mod.find_cloudflared():
                        anywhere_mod.start_tunnel(self.phone.port)
                except Exception:
                    pass
        self.tray_icon = start_tray(self)
        self.root.after(1000, self.scheduler_tick)
        self._phone_intro_pending = not bool(self.cfg.get("phone_link_shown"))
        needs_key = provider_info(self.cfg)["needs_key"] and not self.cfg.get("api_key", "").strip()
        if needs_key or self._hotkey_error:
            self.open_settings(first_run=True, note=self._hotkey_error or "")
        else:
            self.root.after(1200, self._maybe_show_first_phone_link)
            self.root.after(1800, self._maybe_start_tutorial)
            self.root.after(3500, self._maybe_resume_mission)
        self.root.mainloop()

    def _start_esc_watcher(self):
        """Press Esc twice within one second to stop the current task, like Freefall."""
        if os.name != "nt" or getattr(self, "_esc_thread", None) is not None:
            return

        def loop():
            tracker = modes.EscTracker(1.0)
            was_down = False
            while not getattr(self, "closed_by_user", False):
                try:
                    down = bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
                    busy = bool(getattr(self, "busy", False))
                    if down and not was_down and busy and tracker.hit():
                        self.post(self.cancel_running)
                    if not busy:
                        tracker.reset()
                    was_down = down
                except Exception:
                    return
                time.sleep(0.04)

        self._esc_thread = threading.Thread(target=loop, daemon=True)
        self._esc_thread.start()

    def restart_hotkeys(self):
        for thread in self.hotkeys:
            thread.stop()
        for thread in self.hotkeys:
            thread.join(timeout=0.6)
        self.hotkeys = []
        main_error = None
        specs = [
            (1, self.cfg.get("hotkey"), self.on_hotkey, "Hotkey", True),
            (2, self.cfg.get("voice_hotkey"), self.on_voice_hotkey, "Voice hotkey", False),
            (3, self.cfg.get("dictate_hotkey"), self.on_dictate_hotkey, "Dictate hotkey", False),
            (4, self.cfg.get("pause_hotkey"), self.on_pause_hotkey, "Pause hotkey", False),
        ]
        used = set()
        for hotkey_id, key, callback, label, is_main in specs:
            hk = (key or "").strip().lower()
            if not hk:
                if is_main:
                    main_error = "The ask hotkey is empty."
                continue
            if hk in used:
                if is_main:
                    main_error = "The ask hotkey is also used by another Clicker hotkey."
                continue
            used.add(hk)
            thread = HotkeyThread(hk, lambda cb=callback: self.post(cb), hotkey_id=hotkey_id)
            thread.start()
            thread.ready.wait(timeout=2.0)
            if thread.error:
                print("%s problem: %s" % (label, thread.error))
                if is_main:
                    main_error = thread.error
            else:
                self.hotkeys.append(thread)
        self.hotkey_thread = self.hotkeys[0] if (self.hotkeys and main_error is None) else None
        self._hotkey_error = main_error
        return main_error

    # --- wake word ("Hey Clicker") ---
    def restart_wake_listener(self):
        old = getattr(self, "wake_listener", None)
        if old is not None:
            try:
                old.stop()
            except Exception:
                pass
        self.wake_listener = None
        if not self.cfg.get("wake_word"):
            return
        listener = WakeListener(self._wake_transcribe, self._wake_paused, self._wake_heard)
        self.wake_listener = listener
        listener.start()

    def _wake_transcribe(self, wav):
        return ai.transcribe(wav, dict(self.cfg))

    def _wake_paused(self):
        try:
            if self.busy or self.bar.recording:
                return True
            running = getattr(self, "realtime_running", None)
            if callable(running) and running():
                return True
            if getattr(self, "settings_win", None) is not None:
                return True
            if getattr(self, "tutorial_step", None):
                return True
            if self.speaker.is_active():
                return True
        except Exception:
            return False
        return False

    def _wake_heard(self, rest):
        self.post(lambda r=rest: self._on_wake(r))

    def _on_wake(self, rest):
        if not self.cfg.get("wake_word"):
            return
        if self.busy or self.bar.recording:
            return
        if getattr(self, "settings_win", None) is not None:
            return
        rest = (rest or "").strip()
        self.closed_by_user = False
        if not self.bar.visible:
            self.bar.show()
        if rest:
            self.bar.set_status("Wake word heard. Asking\u2026")
            self.submit(rest)
        else:
            self.bar.start_talk(wake=True)

    # --- real-time voice mode (talk over Clicker) ---
    def realtime_running(self):
        listener = getattr(self, "realtime_voice", None)
        if listener is None:
            return False
        try:
            return bool(listener.running())
        except Exception:
            return False

    def set_realtime_voice(self, enabled, save=True, quiet=False):
        """Turn continuous talk-over voice mode on or off."""
        enabled = bool(enabled)
        old = getattr(self, "realtime_voice", None)
        if old is not None:
            try:
                old.stop()
            except Exception:
                pass
            self.realtime_voice = None
        if enabled and hasattr(ai, "can_transcribe") and not ai.can_transcribe(self.cfg):
            if save:
                self.cfg["realtime_voice"] = False
                try:
                    save_config(self.cfg)
                except Exception:
                    pass
            msg = ("Real-time voice needs voice input. Add a Google Gemini key in Settings, "
                   "or install offline Whisper (pip install faster-whisper).")
            if not quiet:
                self.show_status(msg)
                try:
                    self.livebar.show(msg)
                    if not getattr(self, "busy", False):
                        self.root.after(3200, self.livebar.hide)
                except Exception:
                    pass
                if getattr(self, "jarvis_win", None) is not None:
                    try:
                        self.jarvis_win.show_status(msg)
                    except Exception:
                        pass
            return False
        if save:
            self.cfg["realtime_voice"] = enabled
            try:
                save_config(self.cfg)
            except Exception:
                pass
        if enabled:
            def on_command(text, early=False, continuation=False):
                self.post(lambda t=text, e=early, c=continuation: self._realtime_command(t, e, c))

            def on_stop(text=""):
                self.post(lambda t=text: self._realtime_stop(t))

            listener = realtime_mod.RealtimeVoiceMode(
                transcribe=lambda wav: ai.transcribe(wav, dict(self.cfg)),
                on_command=on_command,
                on_stop=on_stop,
                status=self._realtime_status,
                echo_check=self._realtime_echo,
            )
            self.realtime_voice = listener
            listener.start()
            msg = "Real-time voice is on. Talk over Clicker. Say stop to stop."
        else:
            msg = "Real-time voice is off."
        if not quiet:
            self.show_status(msg)
            if getattr(self, "bar", None) is not None and getattr(self.bar, "visible", False):
                self.bar.set_status(msg)
            try:
                self.livebar.show(msg)
                if not getattr(self, "busy", False):
                    self.root.after(2600, self.livebar.hide)
            except Exception:
                pass
            if getattr(self, "jarvis_win", None) is not None:
                try:
                    self.jarvis_win.show_status(msg)
                except Exception:
                    pass
        return enabled

    def _realtime_status(self, text):
        def apply():
            try:
                if getattr(self, "bar", None) is not None and getattr(self.bar, "visible", False):
                    self.bar.set_status(text)
                if getattr(self, "jarvis_win", None) is not None:
                    self.jarvis_win.show_status(text)
                if getattr(self, "busy", False):
                    self.livebar.show(text)
            except Exception:
                pass
        try:
            self.post(apply)
        except Exception:
            pass

    def _realtime_echo(self, text):
        try:
            if self.speaker.is_active():
                return realtime_mod.looks_like_echo(text, getattr(self, "_last_spoken_text", ""))
        except Exception:
            pass
        return False

    def _handle_realtime_phrase(self, text):
        if realtime_mod.is_mode_off_command(text):
            self.set_realtime_voice(False)
            return True
        if realtime_mod.is_mode_on_command(text):
            self.set_realtime_voice(True)
            return True
        return False

    def _realtime_stop(self, text=""):
        """Stop speech and the running task. Keep listening unless the user said to stop listening."""
        if realtime_mod.is_mode_off_command(text or ""):
            self.set_realtime_voice(False)
            return
        self._realtime_queue = []
        try:
            self.speaker.stop()
        except Exception:
            pass
        if getattr(self.bar, "hands_free", False):
            try:
                self.bar.stop_hands_free()
            except Exception:
                pass
        was_busy = bool(getattr(self, "busy", False))
        if was_busy:
            self.cancel_running()
        try:
            self.set_pet("idle")
        except Exception:
            pass
        msg = "Stopped. Real-time voice is still on. Talk when ready." if self.realtime_running() else "Stopped."
        try:
            if getattr(self, "bar", None) is not None and getattr(self.bar, "visible", False):
                self.bar.set_status(msg)
            if getattr(self, "jarvis_win", None) is not None:
                self.jarvis_win.show_status(msg)
            if not was_busy:
                self.livebar.show(msg)
                self.root.after(1800, self.livebar.hide)
        except Exception:
            pass

    def _realtime_command(self, text, early=False, continuation=False):
        """Start a command heard by real-time voice. New talk cancels the old task and starts the new one."""
        text = " ".join(str(text or "").split()).strip()
        if not text:
            return
        if self._handle_realtime_phrase(text):
            return
        if realtime_mod.is_stop_command(text):
            self._realtime_stop(text)
            return
        self.closed_by_user = False
        queue = list(getattr(self, "_realtime_queue", []) or [])
        if continuation:
            if self.busy:
                queue.append(text)
                self._realtime_queue = queue
                try:
                    self.livebar.show("Queued the rest of your request...")
                except Exception:
                    pass
                return
            self._realtime_queue = queue
            self.submit(text)
            return
        if self.busy:
            self._realtime_queue = [text]
            try:
                self.speaker.stop()
                self.livebar.show("Switching to your new request...")
            except Exception:
                pass
            self.cancel_running()
            return
        self._realtime_queue = queue
        self.submit(text)

    def _next_realtime(self):
        """Run the next real-time voice follow-up once the current task is done."""
        if getattr(self, "busy", False):
            return
        queue = list(getattr(self, "_realtime_queue", []) or [])
        if not queue:
            return
        text = queue.pop(0)
        self._realtime_queue = queue
        self.closed_by_user = False
        try:
            self.submit(text)
        except Exception:
            pass

    def apply_config(self, cfg):
        old_hotkey = self.cfg.get("hotkey")
        old_voice = self.cfg.get("voice_hotkey")
        old_dictate = self.cfg.get("dictate_hotkey")
        old_pause = self.cfg.get("pause_hotkey")
        try:
            save_config(cfg)
        except OSError as exc:
            return "Could not save the settings: %s" % exc
        self.cfg = cfg
        pal = theme.set_accent(cfg)
        overlay_mod.apply_theme(pal)
        panel_mod.apply_theme(pal)
        self.bar.apply_theme(pal)
        if getattr(self, "jarvis_win", None) is not None:
            try:
                self.jarvis_win.apply_theme(pal)
                self.jarvis_win.persona_label.config(text=persona_name(cfg))
            except Exception:
                pass
        if getattr(self, "mini_jarvis", None) is not None:
            try:
                self.mini_jarvis.pal = pal
            except Exception:
                pass
        if self.panel_win is not None:
            try:
                self.panel_win.close()
            except Exception:
                pass
        self.pet.set_enabled(bool(cfg.get("show_pet", True)))
        if hasattr(self.pet, "set_shape"):
            self.pet.set_shape(avatar_shape(cfg))
        self.overlay.speaker = persona_name(cfg)
        self.livebar.speaker = persona_name(cfg)
        if (cfg.get("hotkey") != old_hotkey or cfg.get("voice_hotkey") != old_voice
                or cfg.get("dictate_hotkey") != old_dictate or cfg.get("pause_hotkey") != old_pause):
            problem = self.restart_hotkeys()
            if problem:
                return problem
        starter = getattr(self, "restart_wake_listener", None)
        if starter is not None:
            starter()
        if hasattr(self, "set_realtime_voice") and hasattr(self, "realtime_running"):
            want = bool(cfg.get("realtime_voice", False))
            if want != self.realtime_running():
                try:
                    self.set_realtime_voice(want, save=False, quiet=True)
                except Exception:
                    pass
        return None

    def after_settings_saved(self, first_run):
        replay = bool(getattr(self, "_replay_tutorial", False))
        self._replay_tutorial = False
        self.bar.show()
        if first_run:
            self.bar.set_status("You are ready. Let us do a quick welcome chat.")
        else:
            self.bar.set_status("Settings saved.")
        self.root.after(250, self._maybe_show_first_phone_link)
        if first_run or replay or tutorial.tutorial_pending(self.store):
            self.root.after(1100, lambda f=replay: self.start_tutorial(force=f))
        else:
            self.root.after(1500, self._maybe_resume_mission)

    # --- welcome tutorial ---
    def _maybe_start_tutorial(self):
        if getattr(self, "tutorial_step", None):
            return
        if tutorial.tutorial_pending(self.store):
            self.start_tutorial()

    def start_tutorial(self, force=False):
        """Run the short welcome chat: ask the name and plans, keep voice on, listen in the background."""
        if force:
            tutorial.reset(self.store)
        step = tutorial.first_step(self.store, force=force)
        if not step:
            return
        cfg = dict(self.cfg)
        changed = False
        if not cfg.get("speak", True):
            cfg["speak"] = True
            changed = True
        if ai.can_transcribe(cfg) and not cfg.get("wake_word"):
            cfg["wake_word"] = True
            self._tutorial_wake_turned = True
            changed = True
        if changed:
            try:
                save_config(cfg)
            except OSError:
                pass
            self.cfg = cfg
            self.restart_wake_listener()
        if step == "done":
            tutorial.finish(self.store)
            self.tutorial_step = None
            self._say_tutorial_done()
            return
        self.tutorial_step = step
        self._ask_tutorial(step)

    def _ask_tutorial(self, step):
        profile = self.store.profile()
        words = tutorial.question(step, name=profile.get("name", ""), speaker=persona_name(self.cfg),
                                  wake_ready=ai.can_transcribe(self.cfg))
        self.bar.show()
        self.bar.set_status("Welcome chat: answer by typing or talking. Press Esc to skip.")
        self.overlay.show(words, [])
        self.speak_text(words, with_pet=True, on_done=self._tutorial_listen)

    def _skip_tutorial(self):
        """Close the welcome chat for good so it does not reopen every time Clicker starts."""
        if not getattr(self, "tutorial_step", None):
            return
        try:
            tutorial.finish(self.store)
        except Exception:
            pass
        self.tutorial_step = None
        if getattr(self, "_tutorial_wake_turned", False):
            self._tutorial_wake_turned = False
            try:
                cfg = dict(getattr(self, "cfg", {}) or {})
                cfg["wake_word"] = False
                save_config(cfg)
                self.cfg = cfg
                starter = getattr(self, "restart_wake_listener", None)
                if starter is not None:
                    starter()
            except Exception:
                pass

    def _tutorial_listen(self):
        if not getattr(self, "tutorial_step", None):
            return
        if self.busy or not self.bar.visible or self.bar.recording:
            return
        self.bar.start_talk(wake=True)

    def _say_tutorial_done(self):
        profile = self.store.profile()
        words = tutorial.question("done", name=profile.get("name", ""), speaker=persona_name(self.cfg),
                                  wake_ready=ai.can_transcribe(self.cfg))
        self.bar.show()
        self.bar.clear_text()
        self.bar.set_status("Welcome chat done. Ask me anything, or say \"Hey Clicker\".")
        self.overlay.show(words, [])
        self.speak_text(words, with_pet=True)
        if self.panel_win is not None:
            self.panel_win.refresh()

    def _tutorial_answer(self, text):
        step = getattr(self, "tutorial_step", None)
        if step == "name":
            tutorial.save_answer(self.store, "name", text)
            self.tutorial_step = "plans"
            self.bar.clear_text()
            self._ask_tutorial("plans")
        elif step == "plans":
            tutorial.save_answer(self.store, "plans", text)
            tutorial.finish(self.store)
            self.tutorial_step = None
            self._tutorial_wake_turned = False
            self._say_tutorial_done()
            try:
                self.root.after(1500, self._maybe_resume_mission)
            except Exception:
                pass
        else:
            self.tutorial_step = None

    def _maybe_show_first_phone_link(self):
        """First run: show and copy the phone link and code once, so new users do not need logs."""
        if not self._phone_intro_pending:
            return
        self._phone_intro_pending = False
        try:
            self.cfg["phone_link_shown"] = True
            save_config(self.cfg)
        except Exception:
            pass
        if getattr(self, "phone", None) is None:
            return
        self.show_phone_link(copy=True)

    # --- windows ---
    def open_settings(self, first_run=False, note=""):
        if self.settings_win is not None:
            try:
                self.settings_win.win.lift()
                self.settings_win.win.focus_force()
            except Exception:
                pass
            return
        self.bar.hide()
        self.overlay.hide()
        self.settings_win = SettingsWindow(self, first_run=first_run, note=note)

    def show_phone_link(self, copy=True):
        """Show the phone link and code in a window and copy them to the clipboard."""
        info = phone_link_info(self)
        if not info["on"]:
            self.livebar.show("Phone remote is off.")
            if not self.busy:
                self.root.after(4000, self.livebar.hide)
        elif copy:
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(info["both"])
            except Exception:
                pass
            self.livebar.show("Phone link and code copied.")
            if not self.busy:
                self.root.after(9000, self.livebar.hide)
        try:
            self.bar.hide()
        except Exception:
            pass
        win = getattr(self, "phone_win", None)
        if win is not None:
            try:
                win.win.lift()
                win.win.focus_force()
                return info
            except Exception:
                self.phone_win = None
        self.phone_win = PhoneLinkWindow(self, copy=copy)
        return info

    def copy_phone_link(self):
        """Copy the phone link and code, and show them in a window (useful when Clicker.exe has no console)."""
        return self.show_phone_link(copy=True)

    def open_panel(self, tab=None):
        if self.panel_win is not None:
            self.panel_win.lift()
            if tab:
                self.panel_win.show_tab(tab)
                self.panel_win.refresh()
            return
        self.panel_win = PanelWindow(self)
        if tab:
            self.panel_win.show_tab(tab)
            self.panel_win.refresh()

    def open_jarvis(self):
        win = getattr(self, "jarvis_win", None)
        if win is not None:
            try:
                if win.win.winfo_exists():
                    self.hide_mini()
                    if getattr(win, "minimized", False) or not win.win.winfo_viewable():
                        win.restore()
                    else:
                        win.lift()
                    self._maybe_start_jarvis_live_voice()
                    return
            except Exception:
                pass
            self.jarvis_win = None
        try:
            self.jarvis_win = JarvisWindow(self)
        except Exception:
            self.jarvis_win = None
        self.hide_mini()
        self._maybe_start_jarvis_live_voice()

    def _maybe_start_jarvis_live_voice(self):
        """Open the Jarvis screen ready to listen as the user speaks when voice input is available."""
        if not self.cfg.get("jarvis_live_listen", True):
            return
        try:
            if hasattr(ai, "can_transcribe") and ai.can_transcribe(self.cfg) and not self.realtime_running():
                self.set_realtime_voice(True, save=False, quiet=True)
        except Exception:
            pass

    def show_mini(self):
        """Show the tiny always-on-top Jarvis screen at the top of the display."""
        mini = getattr(self, "mini_jarvis", None)
        if mini is not None:
            try:
                if mini.win.winfo_exists():
                    mini.show()
                    return
            except Exception:
                pass
            self.mini_jarvis = None
        try:
            mini = JarvisMini(self)
            mini.win.protocol("WM_DELETE_WINDOW", self.hide_mini)
            self.mini_jarvis = mini
            mini.show()
        except Exception:
            self.mini_jarvis = None

    def hide_mini(self):
        mini = getattr(self, "mini_jarvis", None)
        if mini is not None:
            mini.hide()

    def toggle_mini(self):
        win = getattr(self, "jarvis_win", None)
        mini = getattr(self, "mini_jarvis", None)
        if win is not None:
            try:
                if win.win.winfo_exists() and win.win.winfo_viewable():
                    win.minimize()
                    return
            except Exception:
                pass
        try:
            if mini is not None and mini.win.winfo_exists():
                self.open_jarvis()
                return
        except Exception:
            pass
        self.show_mini()

    def _sync_mini(self):
        mini = getattr(self, "mini_jarvis", None)
        if mini is None:
            return
        win = getattr(self, "jarvis_win", None)
        if win is not None:
            try:
                if win.win.winfo_viewable():
                    try:
                        self.pal = theme.palette(self.cfg)
                    except Exception:
                        pass
            except Exception:
                pass

    def close_mini_from_jarvis(self):
        self.hide_mini()
        mini = getattr(self, "mini_jarvis", None)
        if mini is not None:
            try:
                mini.close()
            except Exception:
                pass
            self.mini_jarvis = None

    def _reset_speech_queue(self):
        """Drop waiting speech from an old or stopped turn."""
        self._speech_epoch = int(getattr(self, "_speech_epoch", 0) or 0) + 1
        self._speech_queue = []
        self._speech_running = False

    def _queue_speech(self, text, on_done=None, speaker=None):
        """Play speech pieces one after another so streamed speech is never cut off or repeated."""
        text = str(text or "").strip()
        if not text and on_done is None:
            return
        if not hasattr(self, "_speech_queue"):
            self._speech_queue = []
            self._speech_epoch = int(getattr(self, "_speech_epoch", 0) or 0)
            self._speech_running = False
        self._speech_queue.append((text, on_done, speaker, self._speech_epoch))
        self._start_next_speech()

    def _start_next_speech(self):
        if getattr(self, "_speech_running", False):
            return
        queue = getattr(self, "_speech_queue", None)
        if not queue:
            return
        epoch = getattr(self, "_speech_epoch", 0)
        while queue:
            text, on_done, speaker, item_epoch = queue.pop(0)
            if item_epoch != epoch:
                continue
            if not text:
                self._speech_running = False
                if on_done is not None:
                    try:
                        self.post(on_done)
                    except Exception:
                        pass
                if getattr(self, "_speech_epoch", 0) != epoch:
                    return
                continue
            if not self.cfg.get("speak", True):
                self._speech_running = False
                if on_done is not None:
                    try:
                        self.post(on_done)
                    except Exception:
                        pass
                if getattr(self, "_speech_epoch", 0) != epoch:
                    return
                continue
            self._speech_running = True
            voice = speaker or self.speaker
            edge_id, vrate, vpitch = voice_settings(self.cfg)
            extra = {"pitch": vpitch} if vpitch else {}

            def finished(e=epoch, d=on_done):
                try:
                    self.post(lambda: self._speech_item_done(e, d))
                except Exception:
                    pass

            try:
                voice.speak(text, vrate, prefer=voice_prefer(self.cfg),
                            edge_voice=edge_id, on_done=finished, **extra)
            except Exception:
                self._speech_running = False
                if on_done is not None:
                    try:
                        self.post(on_done)
                    except Exception:
                        pass
                continue
            try:
                self._speech_gen = int(getattr(self, "_speech_gen", 0) or 0) + 1
                gen = self._speech_gen
                self.set_pet("speaking")
                ms = int(min(14000, max(1500, 500 + 55 * len(text))))
                self.root.after(ms, lambda g=gen: self.set_pet("idle")
                                if g == getattr(self, "_speech_gen", 0) else None)
            except Exception:
                pass
            return

    def _speech_item_done(self, epoch, on_done=None):
        if epoch != getattr(self, "_speech_epoch", 0):
            return
        self._speech_running = False
        self._start_next_speech()
        if not getattr(self, "_speech_running", False) and not getattr(self, "_speech_queue", None):
            try:
                self.set_pet("idle")
            except Exception:
                pass
            if on_done is not None:
                try:
                    on_done()
                except Exception:
                    pass

    def speak_narration(self, text):
        """Queue a working note without repeating the first sentence already spoken while streaming."""
        text = (text or "").strip()
        if not text:
            return
        early = str(getattr(self, "_early_spoken", "") or "").strip()
        early_sp = speech_text(early)
        narration_sp = speech_text(text) or text
        if early:
            self._early_spoken = ""
        if not self.cfg.get("speak", True):
            return
        if early_sp and (narration_sp.startswith(early_sp) or early_sp.startswith(narration_sp)):
            rest = narration_sp[len(early_sp):].strip() if narration_sp.startswith(early_sp) else ""
            if rest:
                self._queue_speech(rest)
            return
        self._queue_speech(narration_sp)

    def stream_text(self, text):
        """Show reply text in the Jarvis screen while the model is still writing it."""
        self._stream_text = str(text or "")
        if getattr(self, "jarvis_win", None) is not None:
            try:
                self.jarvis_win.stream_reply(self._stream_text)
            except Exception:
                pass
        if (self._stream_text and self.busy and self.cfg.get("speak", True)
                and not getattr(self, "_early_spoken", "")):
            chunk = self._first_sentence(self._stream_text)
            if chunk:
                self._early_spoken = chunk
                self._early_token = int(getattr(self, "_early_token", 0) or 0) + 1
                try:
                    self._queue_speech(chunk)
                    if getattr(self, "jarvis_win", None) is not None:
                        self.jarvis_win.show_status("Speaking...")
                except Exception:
                    pass

    @staticmethod
    def _first_sentence(text):
        """Return the first complete sentence of a streaming reply, if one is ready."""
        text = " ".join(str(text or "").split())
        if len(text) < 12:
            return ""
        for mark in (". ", "! ", "? ", ".", "!", "?"):
            idx = text.find(mark)
            if 0 <= idx < 220:
                end = idx + (len(mark) if mark.endswith(" ") else len(mark))
                chunk = text[:end].strip()
                if len(chunk) >= 12:
                    return chunk
        return ""

    def _speak_after_early(self, text, early, on_done=None, speaker=None):
        """Queue the rest of a reply after the early first sentence, so each part is spoken once."""
        spoken = speech_text(text)
        early_sp = speech_text(early)
        if early_sp and spoken.startswith(early_sp):
            rest = spoken[len(early_sp):].strip()
        elif early_sp and early_sp.startswith(spoken):
            rest = ""
        else:
            rest = spoken
        if not spoken or not self.cfg.get("speak", True):
            self.set_pet("idle")
            if on_done is not None:
                try:
                    self.root.after(200, on_done)
                except Exception:
                    pass
            return
        self._last_spoken_text = spoken
        listener = getattr(self, "realtime_voice", None)
        if listener is not None:
            try:
                listener.set_spoken(spoken)
            except Exception:
                pass
        self._queue_speech(rest, on_done=on_done, speaker=speaker)

    def jarvis_ask(self, text):
        """Ask from the Jarvis screen without showing the small ask bar. Talk or type over Jarvis to interrupt."""
        text = (text or "").strip()
        if not text:
            return
        if self.busy:
            self.cancel_running()
            tries = int(getattr(self, "_jarvis_retry", 0) or 0)
            if tries < 50:
                self._jarvis_retry = tries + 1
                if getattr(self, "jarvis_win", None) is not None:
                    self.jarvis_win.show_status("Interrupting Jarvis...")
                try:
                    self.root.after(120, lambda: self.jarvis_ask(text))
                except Exception:
                    pass
            return
        self._jarvis_retry = 0
        try:
            self.speaker.stop()
        except Exception:
            pass
        self.closed_by_user = False
        self.start_task(text, prompt_bar=False, kind="ask")

    def open_bar(self):
        self.bar.show()

    def quit_app(self):
        self.closed_by_user = True
        self.cancel_event.set()
        listener = getattr(self, "realtime_voice", None)
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass
        self.pet.alive = False
        try:
            self.recorder.cancel()
            self.speaker.stop()
        except Exception:
            pass
        for thread in self.hotkeys:
            thread.stop()
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        if self.phone is not None:
            try:
                self.phone.stop()
            except Exception:
                pass
        if self.bridge is not None:
            try:
                self.bridge.stop()
            except Exception:
                pass
        try:
            stop_shares()
            self.livebar.hide()
        except Exception:
            pass
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    # --- desktop pet ---
    def set_pet(self, state):
        try:
            self.pet.set_state(state)
        except Exception:
            pass

    def speak_text(self, text, with_pet=True, speaker=None, on_done=None):
        spoken = speech_text(text)
        if not spoken or not self.cfg.get("speak", True):
            if on_done is not None:
                self.root.after(250, on_done)
            return
        voice = speaker or self.speaker
        self._last_spoken_text = spoken
        listener = getattr(self, "realtime_voice", None)
        if listener is not None:
            try:
                listener.set_spoken(spoken)
            except Exception:
                pass
        edge_id, vrate, vpitch = voice_settings(self.cfg)
        extra = {"pitch": vpitch} if vpitch else {}
        if on_done is not None:
            def finished():
                try:
                    self.post(on_done)
                except Exception:
                    pass
            voice.speak(spoken, vrate, prefer=voice_prefer(self.cfg),
                        edge_voice=edge_id, on_done=finished, **extra)
        else:
            voice.speak(spoken, vrate, prefer=voice_prefer(self.cfg),
                        edge_voice=edge_id, **extra)
        if with_pet:
            self._speech_gen += 1
            gen = self._speech_gen
            self.set_pet("speaking")
            ms = int(min(14000, max(1500, 500 + 55 * len(spoken))))
            self.root.after(ms, lambda: self.set_pet("idle") if gen == self._speech_gen else None)

    # --- hotkeys ---
    def on_hotkey(self):
        if self.busy:
            self.cancel_running()
            return
        if self.bar.recording:
            self.bar.stop_talk()
            return
        if self.bar.visible or self.overlay.visible:
            self.close_all()
        else:
            self.bar.show()

    def on_voice_hotkey(self):
        if self.busy:
            return
        if self.bar.recording:
            self.bar.stop_talk()
        elif self.bar.visible:
            self.bar.start_talk()
        else:
            self.bar.show()
            self.bar.start_talk()

    def on_dictate_hotkey(self):
        if self.busy:
            return
        if self.bar.recording:
            self.bar.stop_talk()
            return
        self.dictate_target = automation.foreground_window()
        self.bar.show()
        self.bar.start_talk(mode="dictate")

    def finish_dictation(self, text):
        text = (text or "").strip()
        self.bar.hide()
        self.overlay.hide()
        if not text:
            self.set_pet("idle")
            return
        target = self.dictate_target
        self.dictate_target = 0

        def work():
            time.sleep(0.15)
            automation.focus_window_handle(target)
            time.sleep(0.12)
            automation.type_text(text)
            return text

        def done(typed):
            self.set_pet("idle")
            self.last_answer = typed
            try:
                self.store.add_history("Dictation", typed, kind="dictation")
            except Exception:
                pass
            self.overlay.show("Typed: " + typed, [])
            self._speech_gen += 1
            gen = self._speech_gen
            self.root.after(3000, lambda: self.overlay.hide() if gen == self._speech_gen else None)

        def failed(message):
            self.set_pet("idle")
            self.bar.show()
            self.bar.set_error("Dictation problem: " + message)

        self.run_bg(work, done, failed)

    def request_from_bridge(self, text):
        text = (text or "").strip()
        if not text or self.busy:
            return
        self.bar.show()
        self.submit(text)

    def receive_extension_context(self, context):
        """Show that the Chrome extension sent the current tab or selected text."""
        context = dict(context or {})
        self.browser_context = context
        title = str(context.get("title") or "Chrome tab")[:120]
        url = str(context.get("url") or "")
        selection = str(context.get("selection") or "")
        if selection:
            summary = "Selected text received from Chrome"
            detail = "%s\n%s" % (title, " ".join(selection.split())[:500])
        else:
            summary = "Chrome tab received: %s" % title
            detail = "%s\n%s" % (title, url)
        try:
            self.livebar.show(summary)
            if not getattr(self, "busy", False):
                self.root.after(3800, self.livebar.hide)
        except Exception:
            pass
        try:
            if getattr(self, "bar", None) is not None:
                self.bar.show()
                self.bar.set_status(summary + ". Ask Clicker about it.")
        except Exception:
            pass
        if getattr(self, "jarvis_win", None) is not None:
            try:
                self.jarvis_win._append("Chrome", detail, "system")
                self.jarvis_win.show_status(summary)
            except Exception:
                pass
        if getattr(self, "panel_win", None) is not None:
            try:
                self.panel_win.refresh()
            except Exception:
                pass

    def submit_from_panel(self, prompt):
        prompt = (prompt or "").strip()
        if not prompt:
            return
        if self.busy:
            self.livebar.show("Still working on the last task. Try again in a moment.")
            return
        self.bar.show()
        self.submit(prompt)

    def _notify_remote(self, text):
        waiter = self._remote_waiter
        self._remote_waiter = None
        if waiter is not None:
            waiter["text"] = text
            self._reply_speaker = waiter.get("speaker")
            waiter["event"].set()

    def remote_ask(self, text, timeout=300, speaker=None):
        """Ask Clicker from the phone and wait for the answer. Safe to call from a worker thread.

        speaker: the app's speaker (or a test double) used to read the reply aloud.
        """
        text = (text or "").strip()
        if not text:
            return "Say or type something first."
        waiter = {"event": threading.Event(), "text": None, "speaker": speaker}

        def begin():
            if self.busy:
                waiter["text"] = "Clicker is still busy with another task. Try again in a moment."
                waiter["event"].set()
                return
            self._remote_waiter = waiter
            self.bar.show()
            self.submit(text)

        self.ui(begin)
        waiter["event"].wait(timeout)
        return waiter["text"] or "Clicker is still working on it. Ask again in a little while for the answer."

    def on_pause_hotkey(self):
        if not self.busy:
            return
        if self.pause_event.is_set():
            self.pause_event.clear()
            self.set_pet("working")
            self.livebar.show("Working\u2026")
        else:
            self.pause_event.set()
            self.speaker.stop()
            self._reset_speech_queue()
            self.set_pet("idle")
            self.livebar.show("Paused. %s continues. %s stops." % (
                self.cfg.get("pause_hotkey", "ctrl+alt+p"), self.cfg.get("hotkey", "ctrl+alt+space")))

    def cancel_running(self):
        if not self.busy:
            return
        self.cancel_event.set()
        self.pause_event.clear()
        self._early_token = int(getattr(self, "_early_token", 0) or 0) + 1
        self._early_spoken = ""
        self.speaker.stop()
        self._reset_speech_queue()
        self.set_pet("idle")
        if self.bar.visible:
            self.bar.set_status("Stopping\u2026")

    def close_all(self):
        self.closed_by_user = True
        if getattr(self, "tutorial_step", None):
            self._skip_tutorial()
        if self.busy:
            self.cancel_event.set()
        self.pause_event.clear()
        if getattr(self.bar, "hands_free", False):
            self.bar.stop_hands_free()
        self.recorder.cancel()
        self.speaker.stop()
        self._reset_speech_queue()
        self._early_spoken = ""
        self.set_pet("idle")
        self.livebar.hide()
        self.bar.hide()
        self.overlay.clear_marks()
        self.overlay.hide()

    # --- tasks ---
    def hide_for_action(self):
        self.bar.hide()
        if self.overlay.marks:
            self.overlay.show_marks(self.overlay.marks)
        else:
            self.overlay.hide()
        self.set_pet("working")

    def show_status(self, text):
        if self.bar.visible:
            self.bar.set_status(text)
        if self.busy:
            self.livebar.show(text)
        if getattr(self, "jarvis_win", None) is not None:
            self.jarvis_win.show_status(text)

    def show_marks(self, marks):
        self.overlay.show_marks(marks)
        self.set_pet("working")

    def submit(self, text=None):
        if self.busy:
            return
        question = (text if text is not None else self.bar.get_text()).strip()
        if not question:
            self.bar.set_status("Type a question, or click Talk.")
            return
        if getattr(self, "tutorial_step", None):
            self._tutorial_answer(question)
            return
        if hasattr(self, "_handle_realtime_phrase") and self._handle_realtime_phrase(question):
            return
        try:
            local = localcmd.try_local(question, self.cfg, annotate=self.show_marks)
        except Exception:
            local = None
        if local:
            if getattr(self, "jarvis_win", None) is not None:
                self.jarvis_win.add_user(question)
            self._finish_local(question, local)
            return
        self.start_task(question, prompt_bar=True, kind="ask")

    def _finish_local(self, question, text):
        _record_turn(self, question, text, "local")
        if getattr(self, "jarvis_win", None) is not None:
            self.jarvis_win.show_reply(text)
        self.overlay.show(text, [])
        self.bar.set_busy(False)
        self.bar.clear_text()
        self.bar.set_status("Done. Ask another, or press Esc to close.")
        if self.bar.visible:
            self.bar.focus_entry()
        self.speak_text(text, with_pet=True, speaker=self._reply_speaker,
                        on_done=getattr(self, "_hands_free_after_answer", None))
        self._reply_speaker = None
        if self.panel_win is not None:
            self.panel_win.refresh()

    def _hands_free_after_answer(self):
        """Start listening again when Hands-free is on, so the user can keep talking."""
        bar = self.bar
        if not getattr(bar, "hands_free", False):
            return
        if self.closed_by_user or not getattr(bar, "visible", False):
            return
        if self.busy or getattr(bar, "recording", False):
            return
        bar.start_talk()

    def start_task(self, question, prompt_bar=True, kind="ask", routine_id=None):
        self.busy = True
        self._early_spoken = ""
        self._early_token = int(getattr(self, "_early_token", 0) or 0) + 1
        self.closed_by_user = False
        self.restore_bar = self.bar.visible or prompt_bar
        self.cancel_event.clear()
        self.bar.set_busy(True)
        self.bar.set_status("Thinking\u2026")
        self.set_pet("thinking")
        self.speaker.stop()
        self._reset_speech_queue()
        self.pause_event.clear()
        self.overlay.clear_marks()
        self.livebar.show("Thinking\u2026")
        if kind == "ask" and self.jarvis_win is not None:
            self.jarvis_win.add_user(question)
            self.jarvis_win.set_busy(True)
            self.jarvis_win.show_status("Thinking...")
        history = list(self.history)
        cfg = dict(self.cfg)
        hooks = _Hooks(self)
        task_kind = kind

        def work():
            try:
                return ("ok", agent.run(question, cfg, history, hooks))
            except agent.Cancelled:
                return ("cancelled", None)

        self.run_bg(work, lambda result: self.finish_task(question, result, task_kind, routine_id),
                    lambda message: self.fail_answer(message, routine_id, task_kind))

    def finish_task(self, question, result, kind="ask", routine_id=None):
        status, raw = result
        self.busy = False
        self.cancel_event.clear()
        self.pause_event.clear()
        self.livebar.hide()
        if hasattr(self, "stream_text"):
            self.stream_text("")
        if status == "cancelled":
            if getattr(self.bar, "hands_free", False):
                self.bar.stop_hands_free()
            self.set_pet("idle")
            self.speaker.stop()
            if hasattr(self, "_reset_speech_queue"):
                self._reset_speech_queue()
                self._early_spoken = ""
            if getattr(self, "jarvis_win", None) is not None:
                self.jarvis_win.set_busy(False)
                self.jarvis_win.show_status("Stopped.")
            self._notify_remote("Stopped.")
            if routine_id:
                try:
                    self.store.record_reminder_result(routine_id, "Stopped before the task finished.")
                except Exception:
                    pass
            if not self.closed_by_user and self.restore_bar:
                self.bar.show()
                self.bar.set_busy(False)
                self.bar.clear_text()
                self.bar.set_status("Stopped.")
                self.bar.focus_entry()
            if kind == "mission":
                self._mission_cancelled()
            elif kind == "workflow":
                self._workflow_cancelled()
            self._next_routine()
            if hasattr(self, "_next_realtime"):
                self._next_realtime()
            return
        mission_state = None
        workflow_state = None
        if kind == "mission":
            mission_state, raw = autonomy.parse_result(raw)
        elif kind == "workflow":
            workflow_state, raw = workflows.parse_result(raw)
        text, points = split_response(raw)
        _record_turn(self, question, text, kind, routine_id)
        if getattr(self, "jarvis_win", None) is not None and kind in ("ask", "mission", "workflow"):
            self.jarvis_win.show_reply(text)
        self.overlay.show(text, points)
        if not self.closed_by_user and (self.restore_bar or self.bar.visible):
            self.bar.show()
        self.bar.set_busy(False)
        self.bar.clear_text()
        self.bar.set_status("Ask a follow-up, or press Esc to close.")
        if self.bar.visible:
            self.bar.focus_entry()
        early = getattr(self, "_early_spoken", "") or ""
        self._early_spoken = ""
        if hasattr(self, "_speak_after_early"):
            try:
                self._speak_after_early(text, early, on_done=getattr(self, "_hands_free_after_answer", None),
                                        speaker=self._reply_speaker)
            except TypeError:
                self._speak_after_early(text, early, on_done=getattr(self, "_hands_free_after_answer", None))
        else:
            self.speak_text(text, with_pet=True, speaker=self._reply_speaker,
                            on_done=getattr(self, "_hands_free_after_answer", None))
        self._reply_speaker = None
        if self.panel_win is not None:
            self.panel_win.refresh()
        if kind == "mission":
            self._mission_round_done(mission_state, text)
        elif kind == "workflow":
            self._workflow_round_done(workflow_state, text)
        self._next_routine()
        if hasattr(self, "_next_realtime"):
            self._next_realtime()

    def fail_answer(self, message, routine_id=None, kind=None):
        if hasattr(self, "stream_text"):
            self.stream_text("")
        self._early_spoken = ""
        self._early_token = int(getattr(self, "_early_token", 0) or 0) + 1
        if hasattr(self, "_reset_speech_queue"):
            self._reset_speech_queue()
            try:
                self.speaker.stop()
            except Exception:
                pass
        if getattr(self.bar, "hands_free", False):
            self.bar.stop_hands_free()
        self.busy = False
        self.cancel_event.clear()
        self.pause_event.clear()
        self.livebar.hide()
        self.set_pet("idle")
        if getattr(self, "jarvis_win", None) is not None:
            self.jarvis_win.show_error(message)
        self._notify_remote("Problem: " + message)
        if routine_id:
            try:
                self.store.record_reminder_result(routine_id, "Task failed: " + str(message))
            except Exception:
                pass
            if self.panel_win is not None:
                self.panel_win.refresh()
        if kind == "mission":
            self._mission_round_failed(message)
        elif kind == "workflow":
            self._workflow_round_failed(message)
        if self.closed_by_user:
            self._next_routine()
            if hasattr(self, "_next_realtime"):
                self._next_realtime()
            return
        self.bar.show()
        self.bar.set_busy(False)
        self.bar.set_error("Problem: " + message)
        self.bar.focus_entry()
        self._next_routine()
        if hasattr(self, "_next_realtime"):
            self._next_realtime()

    # --- self-running missions ---
    def _maybe_resume_mission(self):
        if getattr(self, "_mission_id", ""):
            return
        if getattr(self, "tutorial_step", None) or getattr(self, "settings_win", None) is not None:
            try:
                self.root.after(2000, self._maybe_resume_mission)
            except Exception:
                pass
            return
        entry = autonomy.active_mission()
        if entry is not None:
            self.begin_mission(entry["id"])

    def begin_mission(self, mission_id):
        """Start or resume one saved mission. It works round by round until done, blocked or stopped."""
        entry = autonomy.get(mission_id)
        if not entry:
            return "No mission has that id."
        if entry.get("status") in ("done", "stopped", "blocked"):
            return "Mission %s is %s. Start a new mission or resume a paused one." % (mission_id, entry.get("status"))
        if entry.get("status") == "paused":
            autonomy.update(mission_id, status="active")
        self._mission_id = mission_id
        self._mission_errors = 0
        self._mission_tick()
        return "Mission %s is running." % mission_id

    def stop_mission(self, mission_id=""):
        mid = str(mission_id or getattr(self, "_mission_id", "") or "").strip()
        if not mid:
            return "No mission to stop."
        entry = autonomy.set_status(mid, "stopped", "Stopped by the user.")
        if not entry:
            return "No mission has that id."
        if getattr(self, "_mission_id", "") == mid:
            self._mission_id = ""
            self._mission_errors = 0
            if getattr(self, "busy", False):
                self.cancel_running()
        return "Stopped mission %s." % mid

    def _mission_tick(self):
        mid = getattr(self, "_mission_id", "")
        if not mid:
            return
        entry = autonomy.get(mid)
        if not entry or entry.get("status") != "active":
            self._mission_id = ""
            return
        if getattr(self, "closed_by_user", False):
            self._mission_cancelled()
            return
        if getattr(self, "busy", False) or getattr(self, "tutorial_step", None) or getattr(self, "settings_win", None) is not None:
            try:
                self.root.after(1500, self._mission_tick)
            except Exception:
                pass
            return
        entry = autonomy.mark_round(mid) or entry
        prompt = autonomy.next_prompt(entry)
        try:
            self.bar.set_status("Mission %s: round %d. Press Esc to pause." % (mid, int(entry.get("round", 0))))
        except Exception:
            pass
        self.start_task(prompt, prompt_bar=False, kind="mission")

    def _mission_cancelled(self):
        mid = getattr(self, "_mission_id", "")
        if not mid:
            return
        autonomy.set_status(mid, "paused", "Paused by the user.")
        self._mission_id = ""
        self._mission_errors = 0
        try:
            self.bar.set_status("Mission %s paused. Ask Clicker to resume the mission." % mid)
        except Exception:
            pass

    def _mission_round_done(self, state, text):
        mid = getattr(self, "_mission_id", "")
        if not mid:
            return
        entry = autonomy.get(mid)
        if not entry:
            self._mission_id = ""
            return
        summary = str(text or "").strip()[:2000]
        if state == "done":
            autonomy.set_status(mid, "done", summary)
            self._mission_id = ""
            self._mission_errors = 0
            try:
                self.bar.set_status("Mission %s done. Ask another, or say \"Hey Clicker\"." % mid)
            except Exception:
                pass
        elif state == "blocked":
            autonomy.set_status(mid, "blocked", summary)
            self._mission_id = ""
            self._mission_errors = 0
            try:
                self.bar.set_status("Mission %s needs you. Read the message." % mid)
            except Exception:
                pass
        else:
            self._mission_errors = 0
            autonomy.update(mid, last_result=summary[:1500])
            try:
                self.bar.set_status("Mission %s: round %d done. Next round starts soon. Press Esc to pause." % (
                    mid, int(entry.get("round", 0) or 0)))
            except Exception:
                pass
            try:
                self.root.after(1800, self._mission_tick)
            except Exception:
                pass

    def _mission_round_failed(self, message):
        mid = getattr(self, "_mission_id", "")
        if not mid:
            return
        entry = autonomy.get(mid)
        if not entry:
            self._mission_id = ""
            return
        errors = int(getattr(self, "_mission_errors", 0) or 0) + 1
        self._mission_errors = errors
        if errors >= 3:
            autonomy.set_status(mid, "blocked", "Stopped after 3 errors in a row: " + str(message)[:1500])
            self._mission_id = ""
            self._mission_errors = 0
            try:
                self.bar.set_status("Mission %s blocked after 3 errors. Read the message." % mid)
            except Exception:
                pass
        else:
            autonomy.update(mid, last_result="Error: " + str(message)[:1500], errors=errors)
            try:
                self.bar.set_status("Mission %s hit a problem. Trying again in a few seconds (%d of 3)." % (mid, errors))
            except Exception:
                pass
            try:
                self.root.after(3000, self._mission_tick)
            except Exception:
                pass

    # --- multiple workflows ---
    def begin_workflow(self, workflow_id):
        """Make a workflow active and run it now, or queue it when Clicker is busy."""
        entry = workflows.get(workflow_id)
        if not entry:
            return "No workflow has that id."
        if entry.get("status") != "active":
            workflows.update(workflow_id, status="active", errors=0)
        if getattr(self, "_workflow_id", "") == workflow_id:
            return "Workflow %s is already running." % workflow_id
        if getattr(self, "busy", False):
            return "Workflow %s is active and queued. It starts after the current task." % workflow_id
        self._workflow_run_one(workflow_id)
        return "Workflow %s is running." % workflow_id

    def _workflow_run_one(self, workflow_id):
        if (getattr(self, "busy", False) or getattr(self, "tutorial_step", None)
                or getattr(self, "settings_win", None) is not None):
            return False
        entry = workflows.get(workflow_id)
        if not entry or entry.get("status") != "active":
            return False
        if getattr(self, "closed_by_user", False):
            self._workflow_cancelled()
            return False
        active = workflows.active_workflows()
        ids = [item.get("id") for item in active]
        if workflow_id in ids:
            self._workflow_cursor = (ids.index(workflow_id) + 1) % max(1, len(ids))
        self._workflow_id = workflow_id
        self._workflow_errors = 0
        entry = workflows.mark_round(workflow_id) or entry
        prompt = workflows.next_prompt(entry)
        try:
            self.bar.set_status("Workflow %s: round %d. Press Esc to pause." % (
                entry.get("name") or workflow_id, int(entry.get("round", 0) or 0)))
        except Exception:
            pass
        self.start_task(prompt, prompt_bar=False, kind="workflow")
        return True

    def _workflow_tick(self):
        """Start the next active workflow in turn when Clicker is free."""
        if getattr(self, "closed_by_user", False):
            return
        if (getattr(self, "busy", False) or getattr(self, "_workflow_id", "")
                or getattr(self, "tutorial_step", None) or getattr(self, "settings_win", None) is not None):
            return
        active = workflows.active_workflows()
        if not active:
            return
        cursor = int(getattr(self, "_workflow_cursor", 0) or 0)
        entry = active[cursor % len(active)]
        self._workflow_run_one(entry["id"])

    def _schedule_workflow_tick(self, delay=1500):
        try:
            self.root.after(delay, self._workflow_tick)
        except Exception:
            pass

    def _workflow_cancelled(self):
        wid = getattr(self, "_workflow_id", "")
        self._workflow_id = ""
        self._workflow_errors = 0
        if not wid:
            return
        entry = workflows.set_status(wid, "paused", "Paused by the user.")
        try:
            self.bar.set_status("Workflow %s paused. Ask Clicker to resume it." % (
                (entry or {}).get("name") or wid))
        except Exception:
            pass

    def _workflow_round_done(self, state, text):
        wid = getattr(self, "_workflow_id", "")
        self._workflow_id = ""
        self._workflow_errors = 0
        entry = workflows.get(wid) if wid else None
        if not entry:
            return
        name = entry.get("name") or wid
        summary = str(text or "").strip()[:2000]
        if state == "done":
            workflows.set_status(wid, "done", summary)
            try:
                self.bar.set_status("Workflow %s done." % name)
            except Exception:
                pass
        elif state == "blocked":
            workflows.set_status(wid, "blocked", summary)
            try:
                self.bar.set_status("Workflow %s needs you. Read the message." % name)
            except Exception:
                pass
        else:
            workflows.update(wid, last_result=summary[:1500], errors=0)
            try:
                self.bar.set_status("Workflow %s: round %d done. Next workflow or round starts soon. Press Esc to pause." % (
                    name, int(entry.get("round", 0) or 0)))
            except Exception:
                pass
        self._schedule_workflow_tick(1400)

    def _workflow_round_failed(self, message):
        wid = getattr(self, "_workflow_id", "")
        entry = workflows.get(wid) if wid else None
        if not entry:
            self._workflow_id = ""
            return
        name = entry.get("name") or wid
        errors = int(entry.get("errors", 0) or 0) + 1
        if errors >= 3:
            workflows.set_status(wid, "blocked", "Stopped after 3 errors in a row: " + str(message)[:1500])
            self._workflow_id = ""
            self._workflow_errors = 0
            try:
                self.bar.set_status("Workflow %s blocked after 3 errors. Read the message." % name)
            except Exception:
                pass
            self._schedule_workflow_tick(1400)
        else:
            workflows.update(wid, last_result="Error: " + str(message)[:1500], errors=errors)
            self._workflow_errors = errors
            try:
                self.bar.set_status("Workflow %s hit a problem. Trying again in a few seconds (%d of 3)." % (
                    name, errors))
            except Exception:
                pass
            try:
                self.root.after(3000, lambda w=wid: self._workflow_retry(w))
            except Exception:
                pass

    def _workflow_retry(self, wid):
        if getattr(self, "_workflow_id", "") != wid:
            return
        self._workflow_id = ""
        self._workflow_errors = 0
        self._workflow_tick()

    def pause_workflow(self, wid):
        entry = workflows.get(wid)
        if not entry:
            return "No workflow has that id."
        workflows.set_status(wid, "paused", "Paused by the user.")
        if getattr(self, "_workflow_id", "") == wid:
            self._workflow_id = ""
            self._workflow_errors = 0
            if getattr(self, "busy", False):
                self.cancel_running()
        return "Paused workflow %s." % wid

    def stop_workflow(self, wid):
        entry = workflows.get(wid)
        if not entry:
            return "No workflow has that id."
        workflows.set_status(wid, "stopped", "Stopped by the user.")
        if getattr(self, "_workflow_id", "") == wid:
            self._workflow_id = ""
            self._workflow_errors = 0
            if getattr(self, "busy", False):
                self.cancel_running()
        return "Stopped workflow %s." % wid

    def resume_workflow(self, wid):
        entry = workflows.get(wid)
        if not entry:
            return "No workflow has that id."
        workflows.update(wid, status="active", errors=0)
        return self.begin_workflow(wid)

    def delete_workflow(self, wid):
        if getattr(self, "_workflow_id", "") == wid:
            self._workflow_id = ""
            self._workflow_errors = 0
            if getattr(self, "busy", False):
                self.cancel_running()
        ok = workflows.delete(wid)
        return "Deleted workflow %s." % wid if ok else "No workflow has that id."

    # --- reminders and routines ---
    def scheduler_tick(self):
        try:
            fired = self.store.due_reminders()
            for entry in fired:
                if entry.get("kind") == "routine":
                    self.post(lambda e=entry: self.start_routine(e))
                else:
                    self.post(lambda e=entry: self.notify_reminder(e))
            if self.panel_win is not None and fired:
                self.panel_win.refresh()
        except Exception:
            traceback.print_exc()
        try:
            if (hasattr(self, "_workflow_id") and not getattr(self, "busy", False)
                    and not getattr(self, "_workflow_id", "") and not getattr(self, "closed_by_user", False)
                    and getattr(self, "tutorial_step", None) is None
                    and getattr(self, "settings_win", None) is None and workflows.active_workflows()):
                self._workflow_tick()
        except Exception:
            traceback.print_exc()
        try:
            self.root.after(1000, self.scheduler_tick)
        except Exception:
            pass

    def notify_reminder(self, entry):
        if entry.get("kind") == "timer":
            text = "Timer finished: " + entry.get("text", "")
        else:
            text = "Reminder: " + entry.get("text", "")
        self.last_answer = text
        try:
            self.store.add_history("Reminder: " + entry.get("text", ""), "", kind="reminder")
        except Exception:
            pass
        self.overlay.show(text, [])
        self.speak_text(text, with_pet=True)
        if self.panel_win is not None:
            self.panel_win.refresh()

    def start_routine(self, entry):
        if self.busy:
            self._routine_queue.append(entry)
            return
        prompt = (entry.get("prompt") or entry.get("text") or "").strip()
        if not prompt:
            return
        print("Clicker task:", prompt)
        self.start_task(prompt, prompt_bar=False, kind="routine", routine_id=entry.get("id", ""))

    def _next_routine(self):
        """Start the next queued scheduled task when Clicker is free."""
        if self.busy:
            return
        while self._routine_queue and not self.busy:
            entry = self._routine_queue.pop(0)
            self.start_routine(entry)

    def copy_answer(self):
        if not self.last_answer:
            self.bar.set_status("Nothing to copy yet.")
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.last_answer)
            self.root.update_idletasks()
            self.bar.set_status("Copied the answer to the clipboard.")
        except Exception:
            self.bar.set_error("Could not copy the answer.")


def main():
    if not _single_instance_guard():
        return 0
    try:
        set_dpi_aware()
        root = tk.Tk()
        root.withdraw()
        try:
            root.iconify()
        except Exception:
            pass
        app = ClickerApp(root)
        app.start()
        return 0
    except Exception:
        _write_crash_log()
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
