"""Jarvis screen inside Windows: see Jarvis talk, type or talk to it, open settings or agents, and shrink to a tiny top widget."""

import math
import tkinter as tk
from tkinter import scrolledtext

from . import ai_accounts, modes, theme
from .config import PROVIDERS
from .overlay import TRANSPARENT
from .personas import persona_name, voice_choices


class JarvisMini:
    """A tiny always-on-top square/round Jarvis orb that sits at the top of the screen."""

    SIZE = 112

    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.pal = theme.palette(app.cfg)
        self.win.configure(bg=TRANSPARENT)
        try:
            self.win.attributes("-transparentcolor", TRANSPARENT)
        except Exception:
            self.win.configure(bg=self.pal["dark"])
        self.win.title("Mini Jarvis")
        self.canvas = tk.Canvas(self.win, width=self.SIZE, height=self.SIZE, bg=TRANSPARENT,
                                highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.pack()
        self.phase = 0.0
        self.alive = True
        self._drag = None
        self._moved = False
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag_move)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Button-3>", lambda _e: self.talk())
        self._place_top()
        self._tick()

    def _place_top(self):
        try:
            from .screen import virtual_screen
            vx, vy, vw, _vh = virtual_screen()
        except Exception:
            vx, vy, vw = 0, 0, 1920
        x = int(vx + (vw - self.SIZE) / 2)
        y = int(vy + 8)
        try:
            self.win.geometry("%dx%d+%d+%d" % (self.SIZE, self.SIZE, x, y))
        except Exception:
            pass

    def _press(self, event):
        self._drag = (event.x_root, event.y_root, self.win.winfo_x(), self.win.winfo_y())
        self._moved = False

    def _drag_move(self, event):
        if not self._drag:
            return
        sx, sy, wx, wy = self._drag
        if abs(event.x_root - sx) + abs(event.y_root - sy) > 4:
            self._moved = True
        self.win.geometry("+%d+%d" % (wx + event.x_root - sx, wy + event.y_root - sy))

    def _release(self, _event):
        moved = self._moved
        self._drag = None
        self._moved = False
        if not moved:
            self.expand()

    def expand(self):
        try:
            self.app.open_jarvis()
        except Exception:
            pass

    def talk(self):
        try:
            self.app.open_jarvis()
            win = getattr(self.app, "jarvis_win", None)
            if win is not None:
                win.talk()
        except Exception:
            pass

    def show(self):
        try:
            self.win.deiconify()
            self.win.lift()
            self.win.attributes("-topmost", True)
        except Exception:
            pass

    def hide(self):
        try:
            self.win.withdraw()
        except Exception:
            pass

    def close(self):
        self.alive = False
        try:
            self.win.destroy()
        except Exception:
            pass

    def _state(self):
        pet = getattr(self.app, "pet", None)
        state = getattr(pet, "state", "idle") or "idle"
        if state == "idle" and getattr(self.app, "busy", False):
            state = "thinking"
        if getattr(getattr(self.app, "bar", None), "recording", False):
            state = "listening"
        return state

    def _tick(self):
        if not self.alive:
            return
        try:
            self.phase += 0.16
            self._draw(self._state())
        except Exception:
            pass
        try:
            self.win.after(45, self._tick)
        except Exception:
            pass

    def _draw(self, state):
        c = self.canvas
        c.delete("all")
        pal = self.pal
        core, ring, bright = pal["core"], pal["ring"], pal["bright"]
        if state == "listening":
            core, ring, bright = "#34d399", "#047857", "#a7f3d0"
        elif state == "thinking":
            core, ring, bright = "#818cf8", "#4338ca", "#c7d2fe"
        elif state == "working":
            core, ring, bright = pal["gold"], pal["ring"], pal["bright"]
        elif state == "speaking":
            core, ring, bright = "#38bdf8", "#0369a1", "#e0f2fe"
        t = self.phase
        size = float(self.SIZE)
        cx, cy = size / 2.0, size / 2.0 + math.sin(t * 0.8) * 1.8
        c.create_oval(3, 3, size - 3, size - 3, fill=pal["dark"], outline=ring, width=3)
        c.create_oval(cx - 42, cy - 42, cx + 42, cy + 42, outline=ring, width=1)
        fast = state in ("thinking", "working")
        rot = t * (1.1 if fast else 0.35)
        for i in range(28):
            a = rot + i * (2.0 * math.pi / 28)
            lit = (i + int(t)) % 4 == 0
            r1 = 32.0 if lit else 36.0
            c.create_line(cx + math.cos(a) * r1, cy + math.sin(a) * r1,
                          cx + math.cos(a) * 41, cy + math.sin(a) * 41,
                          fill=bright if lit else ring, width=2 if lit else 1)
        pulse = math.sin(t * 2.2) * 1.8
        radius = 10.0 + (1.8 if state == "speaking" else 0.0) + math.sin(t * 3.0) * 1.4
        rot_deg = (rot * 57.2958) % 360
        for i in range(3):
            c.create_arc(cx - 26, cy - 26, cx + 26, cy + 26, start=(rot_deg + i * 120) % 360,
                         extent=56, style="arc", outline=core, width=3)
        c.create_oval(cx - 19 - pulse, cy - 19 - pulse, cx + 19 + pulse, cy + 19 + pulse,
                      outline=bright, width=2)
        c.create_oval(cx - radius - 3, cy - radius - 3, cx + radius + 3, cy + radius + 3, fill=ring, outline="")
        c.create_oval(cx - radius, cy - radius, cx + radius, cy + radius, fill=core, outline="")
        c.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill="#ffffff", outline="")
        if state == "listening":
            for k in range(2):
                rr = 27.0 + ((t * 1.3 + k * 0.5) % 1.0) * 16.0
                c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, outline=bright, width=1)
            self._bars(c, cx, size - 9, t, core, bright, 7, 9.0, 14.0)
        elif state == "speaking":
            self._bars(c, cx, size - 8, t, core, bright, 9, 9.0, 24.0)
        elif state in ("thinking", "working"):
            for i in range(4):
                a = t * (2.6 if state == "thinking" else 1.7) + i * (2.0 * math.pi / 4.0)
                px, py = cx + math.cos(a) * 31.0, cy + math.sin(a) * 31.0
                c.create_oval(px - 2.4, py - 2.4, px + 2.4, py + 2.4, fill=bright, outline="")

    def _bars(self, c, cx, base_y, t, core, bright, count, gap, amp):
        start_x = cx - (count - 1) * gap / 2.0
        for i in range(count):
            level = abs(math.sin(t * 5.5 + i * 0.9)) * 0.6 + abs(math.sin(t * 8.7 + i * 1.7)) * 0.4
            h = 2.5 + level * amp
            c.create_line(start_x + i * gap, base_y, start_x + i * gap, base_y - h,
                          fill=bright if i % 2 == 0 else core, width=2, capstyle="round")


class JarvisWindow:
    """A full Jarvis screen with a living orb, conversation, settings, controls and mini mode."""

    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("Jarvis - Clicker")
        self.win.geometry("680x860")
        self.win.minsize(560, 700)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.pal = theme.palette(app.cfg)
        self.win.configure(bg=self.pal["dark"])
        self.phase = 0.0
        self._alive = True
        self._interrupt_tries = 0
        self._streaming = False
        self._stream_mark = None
        self._settings_open = False
        self._label_to_key = {info["label"]: key for key, info in PROVIDERS.items()}
        self._key_to_label = {key: info["label"] for key, info in PROVIDERS.items()}
        self._build()
        self.apply_theme(self.pal)
        self._load_history()
        self._update_live_button()
        self._tick()
        try:
            self.win.after(80, self.lift)
        except Exception:
            pass

    def _build(self):
        self.header = tk.Frame(self.win, bg=self.pal["dark"])
        self.header.pack(fill="x", padx=14, pady=(12, 4))
        self.title_label = tk.Label(self.header, text="J A R V I S", bg=self.pal["dark"], fg=self.pal["core"],
                                    font=("Segoe UI", -19, "bold"))
        self.title_label.pack(side="left")
        self.persona_label = tk.Label(self.header, text=persona_name(self.app.cfg), bg=self.pal["dark"],
                                      fg=self.pal["bright"], font=("Segoe UI", -10))
        self.persona_label.pack(side="left", padx=(10, 0), pady=(6, 0))
        close_btn = self._button(self.header, "Close", self.close)
        close_btn.pack(side="right", padx=2)
        self.settings_btn = self._button(self.header, "Settings", self.toggle_settings)
        self.settings_btn.pack(side="right", padx=2)
        self.mini_btn = self._button(self.header, "Mini", self.minimize)
        self.mini_btn.pack(side="right", padx=2)
        self.lift_btn = self._button(self.header, "Front", self.lift)
        self.lift_btn.pack(side="right", padx=2)
        self._header_buttons = [close_btn, self.settings_btn, self.mini_btn, self.lift_btn]
        self.rule = tk.Frame(self.win, bg=self.pal["core"], height=2)
        self.rule.pack(fill="x", padx=16, pady=(2, 4))

        self.orb_frame = tk.Frame(self.win, bg=self.pal["dark"])
        self.orb_frame.pack(fill="x", pady=(2, 0))
        self.canvas = tk.Canvas(self.orb_frame, width=220, height=220, bg=self.pal["dark"],
                                highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.pack()
        self.canvas.bind("<Button-1>", lambda _e: self.talk())
        self.status_label = tk.Label(self.orb_frame, text="Tap the character or Talk to speak", bg=self.pal["dark"],
                                     fg=self.pal["bright"], font=("Segoe UI", -11, "bold"))
        self.status_label.pack(pady=(0, 2))
        self.stream_label = tk.Label(self.orb_frame, text="", bg=self.pal["dark"], fg=self.pal["bright"],
                                     font=("Segoe UI", -10), wraplength=600, justify="center")
        self.stream_label.pack(pady=(0, 2))

        self.settings_frame = tk.Frame(self.win, bg=self.pal["dark"], highlightbackground=self.pal["ring"],
                                       highlightthickness=1)
        self._build_settings()

        self.log = scrolledtext.ScrolledText(self.win, bg=self.pal["panel"], fg="#e6fbff", relief="flat",
                                             wrap="word", font=("Segoe UI", -11), padx=10, pady=8,
                                             height=13, state="disabled")
        self.log.pack(fill="both", expand=True, padx=14, pady=(4, 6))
        self.log.tag_config("user", foreground=self.pal["bright"])
        self.log.tag_config("assistant", foreground="#e6fbff")
        self.log.tag_config("system", foreground=self.pal["gold"])

        self.hint_label = tk.Label(self.win, text="Type or talk to Jarvis. Enter sends, Shift+Enter adds a new line. Tap Mini to shrink to a tiny top screen.",
                                   bg=self.pal["dark"], fg="#9fd8ea", font=("Segoe UI", -9), anchor="w")
        self.hint_label.pack(fill="x", padx=16)
        self.input_row = tk.Frame(self.win, bg=self.pal["dark"])
        self.input_row.pack(fill="x", padx=14, pady=(0, 4))
        self.entry = tk.Text(self.input_row, bg=self.pal["panel"], fg="#e6fbff",
                             insertbackground=self.pal["bright"], relief="flat", font=("Segoe UI", -12),
                             height=3, wrap="word", padx=8, pady=7)
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.entry.bind("<Return>", self._on_return)
        self.entry.bind("<KP_Enter>", self._on_return)
        self.entry.bind("<Shift-Return>", lambda _e: None)
        self.send_btn = self._button(self.input_row, "Send", self.send, accent=True)
        self.send_btn.pack(side="left", padx=2)

        self.action_row = tk.Frame(self.win, bg=self.pal["dark"])
        self.action_row.pack(fill="x", padx=14, pady=(0, 12))
        self.talk_btn = self._button(self.action_row, "Talk", self.talk)
        self.talk_btn.pack(side="left", padx=(0, 4))
        self.stop_btn = self._button(self.action_row, "Stop", self.stop)
        self.stop_btn.pack(side="left", padx=4)
        self.live_btn = self._button(self.action_row, "Live voice", self.toggle_live_voice)
        self.live_btn.pack(side="left", padx=4)
        self._button(self.action_row, "Agents", lambda: self.app.open_panel(tab="Agents")).pack(side="left", padx=4)
        self._button(self.action_row, "Suggestions", lambda: self.app.open_panel(tab="Suggestions")).pack(side="left", padx=4)
        self._button(self.action_row, "Phone link", lambda: self.app.show_phone_link(copy=True)).pack(side="right", padx=2)

    def _build_settings(self):
        pal = self.pal
        pad = {"padx": 8, "pady": 3}
        tk.Label(self.settings_frame, text="JARVIS SETTINGS (same as Clicker Settings)", bg=pal["dark"],
                 fg=pal["core"], font=("Segoe UI", -10, "bold")).grid(row=0, column=0, columnspan=4, sticky="w", padx=10, pady=(6, 2))
        cfg = self.app.cfg
        self.q_provider_var = tk.StringVar(value=self._key_to_label.get(cfg.get("provider"), PROVIDERS["free"]["label"]))
        self.q_key_var = tk.StringVar(value=cfg.get("api_key", ""))
        self.q_url_var = tk.StringVar(value=cfg.get("base_url", ""))
        self.q_model_var = tk.StringVar(value=cfg.get("model", ""))
        self.q_voice_var = tk.StringVar(value="")
        self.q_speak_var = tk.BooleanVar(value=bool(cfg.get("speak", True)))
        self.q_live_var = tk.BooleanVar(value=bool(cfg.get("realtime_voice", False)))
        self.q_voice_choices = voice_choices(cfg)
        self.mode_labels = {modes.MODE_LABELS[key].split(" (")[0]: key for key in modes.MODES}
        self.speed_labels = {modes.SPEED_LABELS[key].split(" (")[0]: key for key in modes.SPEEDS}
        self.q_mode_var = tk.StringVar(value=next(label for label, key in self.mode_labels.items()
                                                  if key == modes.current_mode(cfg)))
        self.q_speed_var = tk.StringVar(value=next(label for label, key in self.speed_labels.items()
                                                   if key == modes.current_speed(cfg)))
        self.q_safety_var = tk.BooleanVar(value=bool(cfg.get("safety_gate", True)))

        def label(text, row, col):
            tk.Label(self.settings_frame, text=text, bg=pal["dark"], fg=pal["bright"],
                     font=("Segoe UI", -10)).grid(row=row, column=col, sticky="w", padx=8, pady=3)

        label("Provider", 1, 0)
        self.q_provider_menu = tk.OptionMenu(self.settings_frame, self.q_provider_var,
                                             *self._key_to_label.values(), command=self._quick_provider_changed)
        self._style_option(self.q_provider_menu)
        self.q_provider_menu.grid(row=1, column=1, sticky="ew", padx=8, pady=3)
        label("Model", 1, 2)
        self.q_model_entry = tk.Entry(self.settings_frame, textvariable=self.q_model_var, bg=pal["panel"],
                                      fg="#e6fbff", insertbackground=pal["bright"], relief="flat", font=("Segoe UI", -10))
        self.q_model_entry.grid(row=1, column=3, sticky="ew", padx=8, pady=3, ipady=3)

        label("API key", 2, 0)
        self.q_key_entry = tk.Entry(self.settings_frame, textvariable=self.q_key_var, bg=pal["panel"],
                                    fg="#e6fbff", insertbackground=pal["bright"], relief="flat", font=("Segoe UI", -10), show="\u2022")
        self.q_key_entry.grid(row=2, column=1, sticky="ew", padx=8, pady=3, ipady=3)
        label("Voice", 2, 2)
        self.q_voice_menu = tk.OptionMenu(self.settings_frame, self.q_voice_var, *self.q_voice_choices.values())
        self._style_option(self.q_voice_menu)
        self.q_voice_menu.grid(row=2, column=3, sticky="ew", padx=8, pady=3)

        label("API address", 3, 0)
        self.q_url_entry = tk.Entry(self.settings_frame, textvariable=self.q_url_var, bg=pal["panel"],
                                    fg="#e6fbff", insertbackground=pal["bright"], relief="flat", font=("Segoe UI", -10))
        self.q_url_entry.grid(row=3, column=1, columnspan=3, sticky="ew", padx=8, pady=3, ipady=3)

        label("Action mode", 4, 0)
        self.q_mode_menu = tk.OptionMenu(self.settings_frame, self.q_mode_var, *self.mode_labels.keys())
        self._style_option(self.q_mode_menu)
        self.q_mode_menu.config(width=13, anchor="w")
        self.q_mode_menu.grid(row=4, column=1, sticky="ew", padx=8, pady=3)
        label("Action speed", 4, 2)
        self.q_speed_menu = tk.OptionMenu(self.settings_frame, self.q_speed_var, *self.speed_labels.keys())
        self._style_option(self.q_speed_menu)
        self.q_speed_menu.config(width=13, anchor="w")
        self.q_speed_menu.grid(row=4, column=3, sticky="ew", padx=8, pady=3)
        self.q_safety_check = tk.Checkbutton(self.settings_frame, text="Safety gate: ask before risky actions (recommended)",
                                             variable=self.q_safety_var, bg=pal["dark"], fg=pal["bright"],
                                             selectcolor=pal["panel"], activebackground=pal["dark"],
                                             activeforeground=pal["bright"], font=("Segoe UI", -10), highlightthickness=0)
        self.q_safety_check.grid(row=5, column=0, columnspan=4, sticky="w", padx=6, pady=2)

        self.q_speak_check = tk.Checkbutton(self.settings_frame, text="Speak replies", variable=self.q_speak_var,
                                            bg=pal["dark"], fg=pal["bright"], selectcolor=pal["panel"],
                                            activebackground=pal["dark"], activeforeground=pal["bright"],
                                            font=("Segoe UI", -10), highlightthickness=0)
        self.q_speak_check.grid(row=6, column=0, columnspan=2, sticky="w", padx=6, pady=2)
        self.q_live_check = tk.Checkbutton(self.settings_frame, text="Listen as I speak (real-time voice)", variable=self.q_live_var,
                                           bg=pal["dark"], fg=pal["bright"], selectcolor=pal["panel"],
                                           activebackground=pal["dark"], activeforeground=pal["bright"],
                                           font=("Segoe UI", -10), highlightthickness=0)
        self.q_live_check.grid(row=6, column=2, columnspan=2, sticky="w", padx=6, pady=2)

        self.q_save_btn = self._button(self.settings_frame, "Save settings", self._quick_save, accent=True)
        self.q_save_btn.grid(row=7, column=0, columnspan=2, sticky="w", padx=8, pady=(2, 8))
        self.q_full_btn = self._button(self.settings_frame, "Open full Settings", self._open_full_settings)
        self.q_full_btn.grid(row=7, column=2, columnspan=2, sticky="w", padx=8, pady=(2, 8))
        self.q_accounts_btn = self._button(self.settings_frame, "AI Accounts & models (ChatGPT + Gemini)", self._open_ai_accounts)
        self.q_accounts_btn.grid(row=8, column=0, columnspan=4, sticky="w", padx=8, pady=(0, 6))
        self.settings_msg = tk.Label(self.settings_frame, text="", bg=pal["dark"], fg=pal["gold"],
                                     font=("Segoe UI", -9), wraplength=620, justify="left")
        self.settings_msg.grid(row=9, column=0, columnspan=4, sticky="w", padx=10, pady=(0, 6))
        try:
            self.settings_frame.columnconfigure(1, weight=1)
            self.settings_frame.columnconfigure(3, weight=1)
        except Exception:
            pass
        self._load_settings_vars()

    def _style_option(self, menu, bg=None):
        menu.config(bg=bg or self.pal["panel"], fg="#e6fbff", activebackground=self.pal["core"],
                    activeforeground=self.pal["dark"], relief="flat", bd=0, highlightthickness=0,
                    font=("Segoe UI", -10))
        try:
            menu["menu"].config(bg=self.pal["panel"], fg="#e6fbff", activebackground=self.pal["core"],
                                activeforeground=self.pal["dark"], font=("Segoe UI", -10))
        except Exception:
            pass

    def _refresh_voice_menu(self):
        choices = voice_choices(self.app.cfg)
        self.q_voice_choices = choices
        saved = str(self.app.cfg.get("voice") or "auto").strip().lower()
        menu = self.q_voice_menu["menu"]
        menu.delete(0, "end")
        for key, label in choices.items():
            menu.add_command(label=label, command=tk._setit(self.q_voice_var, label))
        self.q_voice_var.set(choices.get(saved, choices.get("auto", "")))

    def _load_settings_vars(self):
        cfg = self.app.cfg
        self.q_provider_var.set(self._key_to_label.get(cfg.get("provider"), PROVIDERS["free"]["label"]))
        self.q_key_var.set(cfg.get("api_key", ""))
        self.q_url_var.set(cfg.get("base_url", ""))
        self.q_model_var.set(cfg.get("model", ""))
        self.q_speak_var.set(bool(cfg.get("speak", True)))
        self.q_live_var.set(bool(self.app.realtime_running()) if hasattr(self.app, "realtime_running") else bool(cfg.get("realtime_voice", False)))
        self.q_mode_var.set(next(label for label, key in self.mode_labels.items()
                                 if key == modes.current_mode(cfg)))
        self.q_speed_var.set(next(label for label, key in self.speed_labels.items()
                                  if key == modes.current_speed(cfg)))
        self.q_safety_var.set(bool(cfg.get("safety_gate", True)))
        self._refresh_voice_menu()
        self.settings_msg.config(text="")

    def _quick_provider_changed(self, _label=None):
        key = self._label_to_key.get(self.q_provider_var.get(), "free")
        info = PROVIDERS.get(key) or PROVIDERS["free"]
        cfg = self.app.cfg
        saved = ai_accounts._profile(cfg, key) if key in ("chatgpt", "gemini_cli", "gemini") else {}
        if key in ("chatgpt", "gemini_cli"):
            self.q_url_var.set("")
            self.q_key_var.set("")
        else:
            self.q_url_var.set(saved.get("base_url") or info["base_url"])
            if saved.get("api_key") is not None and (saved.get("api_key") or str(cfg.get("provider") or "") != key):
                self.q_key_var.set(saved.get("api_key") or "")
        self.q_model_var.set(saved.get("model") or info["model"])
        note = info.get("note") or ""
        if info.get("needs_key"):
            note = (info.get("key_hint") or "Get a key") + ": " + info.get("key_url", "") + (" " + note if note else "")
        if key in ("chatgpt", "gemini_cli"):
            note = "Sign in and pick models with AI Accounts & models below."
        self.settings_msg.config(text=note)

    def _quick_save(self):
        key = self._label_to_key.get(self.q_provider_var.get(), "free")
        info = PROVIDERS.get(key) or PROVIDERS["free"]
        cfg = dict(self.app.cfg)
        chosen_voice = next((k for k, v in self.q_voice_choices.items() if v == self.q_voice_var.get()), cfg.get("voice", "auto"))
        ai_accounts.remember_profile(cfg, cfg.get("provider"), api_key=cfg.get("api_key", ""),
                                     base_url=cfg.get("base_url", ""), model=cfg.get("model", ""))
        account_provider = key in ("chatgpt", "gemini_cli")
        model = self.q_model_var.get().strip() or (ai_accounts.default_model(key) if account_provider else "")
        cfg.update({
            "provider": key,
            "api_key": "" if account_provider else self.q_key_var.get().strip(),
            "base_url": "" if account_provider else (self.q_url_var.get().strip() or info["base_url"]),
            "model": model,
            "voice": chosen_voice,
            "speak": bool(self.q_speak_var.get()),
            "realtime_voice": bool(self.q_live_var.get()),
            "action_mode": self.mode_labels.get(self.q_mode_var.get(), "drive"),
            "action_speed": self.speed_labels.get(self.q_speed_var.get(), "balanced"),
            "safety_gate": bool(self.q_safety_var.get()),
        })
        if info.get("needs_key") and not cfg["api_key"]:
            self.settings_msg.config(text=info.get("key_error") or "Paste your API key first.")
            return
        if not cfg["model"]:
            self.settings_msg.config(text="Add a model name.")
            return
        if not cfg["base_url"] and not account_provider:
            self.settings_msg.config(text="Add the API address.")
            return
        ai_accounts.remember_profile(cfg, key, api_key=cfg.get("api_key", ""),
                                     base_url=cfg.get("base_url", ""), model=cfg.get("model", ""))
        problem = self.app.apply_config(cfg)
        if problem:
            self.settings_msg.config(text=str(problem))
            return
        self.settings_msg.config(text="Saved. Jarvis uses these settings now.")
        self._update_live_button()
        self.show_status("Settings saved.")

    def _open_ai_accounts(self):
        from .app import AccountsWindow
        existing = getattr(self.app, "accounts_win", None)
        if existing is not None:
            try:
                existing.win.lift()
                existing.win.focus_force()
                return
            except Exception:
                self.app.accounts_win = None
        AccountsWindow(self.app)

    def _open_full_settings(self):
        self.app.open_settings()

    def toggle_settings(self):
        self._settings_open = not self._settings_open
        if self._settings_open:
            self._load_settings_vars()
            try:
                self.settings_frame.pack(fill="x", padx=14, pady=(2, 4), before=self.log)
            except Exception:
                self.settings_frame.pack(fill="x", padx=14, pady=(2, 4))
            self.settings_btn.config(text="Hide settings")
            self.show_status("Settings are open below the character.")
        else:
            try:
                self.settings_frame.pack_forget()
            except Exception:
                pass
            self.settings_btn.config(text="Settings")
            self.show_status("Ready")

    def _update_live_button(self):
        try:
            running = bool(self.app.realtime_running())
        except Exception:
            running = False
        try:
            self.live_btn.config(text="Live voice: On" if running else "Live voice: Off")
        except Exception:
            pass

    def _button(self, parent, text, command, accent=False):
        return tk.Button(parent, text=text, command=command,
                         bg=self.pal["ring"] if accent else self.pal["panel"], fg="#e6fbff",
                         activebackground=self.pal["core"], activeforeground=self.pal["dark"],
                         relief="flat", bd=0, font=("Segoe UI", -11, "bold" if accent else "normal"),
                         padx=11, pady=6, cursor="hand2", highlightthickness=0)

    def _on_return(self, _event=None):
        if _event is not None and getattr(_event, "state", 0) & 0x0001:
            return None
        self.send()
        return "break"

    def _get_input(self):
        try:
            return self.entry.get("1.0", "end").strip()
        except Exception:
            return ""

    def _clear_input(self):
        try:
            self.entry.delete("1.0", "end")
        except Exception:
            pass

    def apply_theme(self, pal):
        self.pal = pal
        self.win.configure(bg=pal["dark"])
        for widget in (self.header, self.orb_frame, self.canvas, self.status_label, self.stream_label,
                       self.input_row, self.action_row, self.settings_frame, self.hint_label):
            try:
                widget.configure(bg=pal["dark"])
            except Exception:
                pass
        self.title_label.configure(bg=pal["dark"], fg=pal["core"])
        self.persona_label.configure(bg=pal["dark"], fg=pal["bright"])
        self.rule.configure(bg=pal["core"])
        self.status_label.configure(bg=pal["dark"], fg=pal["bright"])
        self.stream_label.configure(bg=pal["dark"], fg=pal["bright"])
        self.hint_label.configure(bg=pal["dark"])
        self.log.configure(bg=pal["panel"])
        self.entry.configure(bg=pal["panel"], insertbackground=pal["bright"])
        self._paint_settings(self.settings_frame)
        for child in self.win.winfo_children():
            self._recolor(child)
        self._update_live_button()

    def _paint_settings(self, widget):
        for child in widget.winfo_children():
            try:
                if isinstance(child, (tk.Frame,)) or (isinstance(child, tk.Label) and child is not self.settings_msg):
                    child.configure(bg=self.pal["dark"])
                    if isinstance(child, tk.Label):
                        child.configure(fg=self.pal["bright"])
                elif isinstance(child, tk.Entry):
                    child.configure(bg=self.pal["panel"], fg="#e6fbff", insertbackground=self.pal["bright"])
                elif isinstance(child, tk.Checkbutton):
                    child.configure(bg=self.pal["dark"], fg=self.pal["bright"], selectcolor=self.pal["panel"],
                                    activebackground=self.pal["dark"], activeforeground=self.pal["bright"])
                elif isinstance(child, tk.OptionMenu):
                    self._style_option(child)
            except Exception:
                pass
            if isinstance(child, tk.Frame) or child is self.settings_frame:
                self._paint_settings(child)

    def _recolor(self, widget):
        if isinstance(widget, tk.Button):
            accent = widget is self.send_btn or widget is self.q_save_btn
            widget.configure(bg=self.pal["ring"] if accent else self.pal["panel"], fg="#e6fbff",
                             activebackground=self.pal["core"], activeforeground=self.pal["dark"])
        for child in widget.winfo_children():
            self._recolor(child)

    def _clear_stream(self):
        if not self._streaming:
            return
        try:
            self.log.configure(state="normal")
            if self._stream_mark:
                self.log.delete(self._stream_mark, "end-1c")
        except Exception:
            pass
        self._streaming = False
        self._stream_mark = None
        try:
            self.log.configure(state="disabled")
        except Exception:
            pass
        try:
            self.stream_label.config(text="")
        except Exception:
            pass

    def stream_reply(self, text):
        """Show a reply while it is still being written, word by word."""
        if not self._alive:
            return
        text = str(text or "").strip()
        if not text:
            self._clear_stream()
            return
        try:
            self.log.configure(state="normal")
            if not self._streaming:
                self._stream_mark = self.log.index("end-1c")
                self.log.insert("end", persona_name(self.app.cfg) + ": ", "assistant")
                self._streaming = True
            else:
                self.log.delete(self._stream_after_prefix(), "end-1c")
            self.log.insert("end", text, "assistant")
            self.log.configure(state="disabled")
            self.log.see("end")
            self.stream_label.config(text=text[-200:])
        except Exception:
            try:
                self.log.configure(state="disabled")
            except Exception:
                pass

    def _stream_after_prefix(self):
        try:
            return self.log.index(self._stream_mark + " + %d chars" % (len(persona_name(self.app.cfg)) + 2))
        except Exception:
            return self.log.index("end-1c")

    def _load_history(self):
        try:
            snap = self.app.store.snapshot()
        except Exception:
            snap = {}
        for item in snap.get("history", [])[-12:]:
            q = item.get("question", "")
            a = item.get("answer", "")
            if q:
                self._append("You", q, "user")
            if a:
                self._append(persona_name(self.app.cfg), a, "assistant")

    def _append(self, who, text, tag="assistant"):
        if not self._alive:
            return
        text = str(text or "").strip()
        if not text:
            return
        self.log.configure(state="normal")
        self.log.insert("end", "%s: %s\n\n" % (who, text), tag)
        self.log.configure(state="disabled")
        self.log.see("end")

    def add_user(self, text):
        self._clear_stream()
        self._append("You", text, "user")

    def show_reply(self, text):
        self._clear_stream()
        self._append(persona_name(self.app.cfg), text, "assistant")
        self.set_busy(False)

    def show_error(self, message):
        self._clear_stream()
        self._append("Jarvis", "Problem: " + str(message), "system")
        self.set_busy(False)

    def show_status(self, text):
        try:
            self.status_label.config(text=str(text)[:100])
        except Exception:
            pass

    def set_busy(self, busy):
        try:
            self.send_btn.config(state="normal", text="Interrupt" if busy else "Send")
        except Exception:
            pass

    def send(self):
        text = self._get_input()
        if not text:
            self.show_status("Type a message first.")
            return
        self._clear_input()
        self.app.jarvis_ask(text)

    def talk(self):
        if getattr(self.app.bar, "recording", False):
            self.app.bar.stop_talk()
            return
        if getattr(self.app, "busy", False) or getattr(getattr(self.app, "pet", None), "state", "") == "speaking":
            self.show_status("Interrupting Jarvis...")
            try:
                if getattr(self.app, "busy", False):
                    self.app.cancel_running()
                self.app.speaker.stop()
            except Exception:
                pass
            self._interrupt_tries = 0
            self._listen_after_interrupt()
            return
        if hasattr(self.app, "realtime_running") and self.app.realtime_running():
            try:
                self.app.speaker.stop()
            except Exception:
                pass
            self.show_status("Listening... speak now.")
            return
        self._start_jarvis_listen()

    def _listen_after_interrupt(self):
        if not self._alive:
            return
        if getattr(self.app, "busy", False) and self._interrupt_tries < 30:
            self._interrupt_tries += 1
            try:
                self.win.after(120, self._listen_after_interrupt)
            except Exception:
                pass
            return
        if hasattr(self.app, "realtime_running") and self.app.realtime_running():
            self.show_status("Stopped. Real-time voice is still on.")
            return
        self._start_jarvis_listen()

    def _start_jarvis_listen(self):
        self.app.bar.show()
        self.app.bar.start_talk()
        self.show_status("Listening... speak now. You can talk over Jarvis to interrupt.")

    def toggle_live_voice(self):
        running = False
        try:
            running = bool(self.app.realtime_running())
        except Exception:
            running = False
        self.app.set_realtime_voice(not running)
        self._update_live_button()
        self.show_status("Real-time voice is off." if running else "Real-time voice is on. Talk whenever you want. Say stop to stop.")

    def stop(self):
        self.app.cancel_running()
        try:
            self.app.speaker.stop()
        except Exception:
            pass
        self._update_live_button()
        self.show_status("Stopped.")

    def minimize(self):
        """Shrink the full Jarvis screen into the tiny top screen."""
        try:
            self.app.show_mini()
            self.win.withdraw()
        except Exception:
            pass

    def restore(self):
        try:
            self.win.deiconify()
            self.lift()
        except Exception:
            pass
        self._update_live_button()

    def lift(self):
        try:
            self.win.deiconify()
            self.win.lift()
            try:
                self.win.attributes("-topmost", True)
                self.win.after(900, lambda: self._drop_topmost())
            except Exception:
                pass
            self.win.focus_force()
            try:
                self.entry.focus_set()
            except Exception:
                pass
        except Exception:
            pass

    def _drop_topmost(self):
        try:
            self.win.attributes("-topmost", False)
        except Exception:
            pass

    def _tick(self):
        if not self._alive:
            return
        try:
            self.phase += 0.16
            state = getattr(getattr(self.app, "pet", None), "state", "idle") or "idle"
            if state == "idle" and getattr(self.app, "busy", False):
                state = "thinking"
            self._draw(state)
            if getattr(self.app, "busy", False):
                live = getattr(getattr(self.app, "livebar", None), "text", "") or "Thinking"
                self.show_status(live)
            elif getattr(self.app.bar, "recording", False):
                self.show_status("Listening...")
            elif getattr(self.app, "realtime_running", lambda: False)():
                self.show_status("Live voice is on. Talk whenever you want. Say stop to stop.")
            else:
                self.show_status({
                    "idle": "Tap the character or Talk to speak", "listening": "Listening...", "thinking": "Thinking...",
                    "working": "Working...", "speaking": "Speaking... (tap the character to interrupt)",
                }.get(state, "Ready"))
            if hasattr(self.app, "_sync_mini"):
                self.app._sync_mini()
        except Exception:
            pass
        try:
            self.win.after(45, self._tick)
        except Exception:
            pass

    def _draw(self, state):
        c = self.canvas
        c.delete("all")
        pal = self.pal
        core, ring, bright = pal["core"], pal["ring"], pal["bright"]
        if state == "listening":
            core, ring, bright = "#34d399", "#047857", "#a7f3d0"
        elif state == "thinking":
            core, ring, bright = "#818cf8", "#4338ca", "#c7d2fe"
        elif state == "working":
            core, ring, bright = pal["gold"], pal["ring"], pal["bright"]
        elif state == "speaking":
            core, ring, bright = "#38bdf8", "#0369a1", "#e0f2fe"
        t = self.phase
        size = 220.0
        cx = size / 2.0
        cy = size / 2.0 + math.sin(t * 0.8) * 2.8
        c.create_oval(cx - 72, cy - 72, cx + 72, cy + 72, fill=pal["panel"], outline=ring, width=1)
        c.create_oval(cx - 92, cy - 92, cx + 92, cy + 92, outline=ring, width=1)
        fast = state in ("thinking", "working")
        rot = t * (1.1 if fast else 0.35)
        for i in range(36):
            a = rot + i * (2.0 * math.pi / 36)
            lit = (i + int(t)) % 4 == 0
            r_out, r_in = 80.0, (68.0 if lit else 74.0)
            c.create_line(cx + math.cos(a) * r_out, cy + math.sin(a) * r_out,
                          cx + math.cos(a) * r_in, cy + math.sin(a) * r_in,
                          fill=bright if lit else ring, width=2 if lit else 1)
        pulse = math.sin(t * 2.2) * 2.8
        radius = 17.0 + (3.6 if state == "speaking" else 0.0) + math.sin(t * 3.0) * 2.2
        rot_deg = (rot * 57.2958) % 360
        for i in range(3):
            c.create_arc(cx - 58, cy - 58, cx + 58, cy + 58, start=(rot_deg + i * 120) % 360,
                         extent=56, style="arc", outline=core, width=5)
        c.create_oval(cx - 40 - pulse, cy - 40 - pulse, cx + 40 + pulse, cy + 40 + pulse,
                      outline=bright, width=2)
        c.create_oval(cx - 26, cy - 26, cx + 26, cy + 26, outline=ring, width=2)
        c.create_oval(cx - radius - 4, cy - radius - 4, cx + radius + 4, cy + radius + 4, fill=ring, outline="")
        c.create_oval(cx - radius, cy - radius, cx + radius, cy + radius, fill=core, outline="")
        c.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill="#ffffff", outline="")
        shape = str(getattr(self.app.cfg, "get", lambda *_: "orb")("avatar", "orb") or "orb")
        if state == "listening":
            for k in range(2):
                rr = 52.0 + ((t * 1.3 + k * 0.5) % 1.0) * 28.0
                c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, outline=bright, width=1)
            self._voice_bars(c, cx, size - 8, t, core, bright, 9, 8.0, 20.0)
        elif state == "speaking":
            self._voice_bars(c, cx, size - 8, t, core, bright, 13, 9.0, 34.0)
        elif state in ("thinking", "working"):
            for i in range(5):
                a = t * (2.6 if state == "thinking" else 1.7) + i * (2.0 * math.pi / 5.0)
                px, py = cx + math.cos(a) * 48.0, cy + math.sin(a) * 48.0
                c.create_oval(px - 3, py - 3, px + 3, py + 3, fill=bright, outline="")

    def _voice_bars(self, c, cx, base_y, t, core, bright, count, gap, amp):
        start_x = cx - (count - 1) * gap / 2.0
        for i in range(count):
            level = abs(math.sin(t * 5.5 + i * 0.9)) * 0.55 + abs(math.sin(t * 8.7 + i * 1.7)) * 0.45
            h = 4.0 + level * amp
            c.create_line(start_x + i * gap, base_y, start_x + i * gap, base_y - h,
                          fill=bright if i % 2 == 0 else core, width=3, capstyle="round")

    def close(self):
        self._alive = False
        try:
            self.app.jarvis_win = None
        except Exception:
            pass
        try:
            if hasattr(self.app, "close_mini_from_jarvis"):
                self.app.close_mini_from_jarvis()
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass
