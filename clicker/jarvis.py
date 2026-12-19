"""Jarvis screen inside Windows: see Jarvis talk, type or talk to it, and open settings or agents."""

import math
import tkinter as tk
from tkinter import scrolledtext

from . import theme
from .personas import persona_name


class JarvisWindow:
    """A full Jarvis screen with a living orb, conversation and controls."""

    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("Jarvis - Clicker")
        self.win.geometry("620x800")
        self.win.minsize(520, 660)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.pal = theme.palette(app.cfg)
        self.win.configure(bg=self.pal["dark"])
        self.phase = 0.0
        self._alive = True
        self._interrupt_tries = 0
        self._build()
        self.apply_theme(self.pal)
        self._load_history()
        self._tick()
        try:
            self.win.after(80, self.lift)
        except Exception:
            pass

    def _build(self):
        self.header = tk.Frame(self.win, bg=self.pal["dark"])
        self.header.pack(fill="x", padx=14, pady=(12, 4))
        self.title_label = tk.Label(self.header, text="J A R V I S", bg=self.pal["dark"], fg=self.pal["core"],
                                    font=("Segoe UI", -18, "bold"))
        self.title_label.pack(side="left")
        self.persona_label = tk.Label(self.header, text=persona_name(self.app.cfg), bg=self.pal["dark"],
                                      fg=self.pal["bright"], font=("Segoe UI", -10))
        self.persona_label.pack(side="left", padx=(10, 0), pady=(6, 0))
        close_btn = self._button(self.header, "Close", self.close)
        close_btn.pack(side="right", padx=2)
        settings_btn = self._button(self.header, "Settings", lambda: self.app.open_settings())
        settings_btn.pack(side="right", padx=2)
        self._header_buttons = [close_btn, settings_btn]
        self.rule = tk.Frame(self.win, bg=self.pal["core"], height=2)
        self.rule.pack(fill="x", padx=16, pady=(2, 4))

        self.orb_frame = tk.Frame(self.win, bg=self.pal["dark"])
        self.orb_frame.pack(fill="x", pady=(2, 0))
        self.canvas = tk.Canvas(self.orb_frame, width=200, height=200, bg=self.pal["dark"],
                                highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.pack()
        self.canvas.bind("<Button-1>", lambda _e: self.talk())
        self.status_label = tk.Label(self.orb_frame, text="Tap the character or Talk to speak", bg=self.pal["dark"],
                                     fg=self.pal["bright"], font=("Segoe UI", -11, "bold"))
        self.status_label.pack(pady=(0, 4))

        self.log = scrolledtext.ScrolledText(self.win, bg=self.pal["panel"], fg="#e6fbff", relief="flat",
                                             wrap="word", font=("Segoe UI", -11), padx=10, pady=8,
                                             height=14, state="disabled")
        self.log.pack(fill="both", expand=True, padx=14, pady=(4, 6))
        self.log.tag_config("user", foreground=self.pal["bright"])
        self.log.tag_config("assistant", foreground="#e6fbff")
        self.log.tag_config("system", foreground=self.pal["gold"])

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
        for widget in (self.header, self.orb_frame, self.canvas, self.status_label, self.input_row, self.action_row):
            try:
                widget.configure(bg=pal["dark"])
            except Exception:
                pass
        self.title_label.configure(bg=pal["dark"], fg=pal["core"])
        self.persona_label.configure(bg=pal["dark"], fg=pal["bright"])
        self.rule.configure(bg=pal["core"])
        self.status_label.configure(bg=pal["dark"], fg=pal["bright"])
        self.log.configure(bg=pal["panel"])
        self.entry.configure(bg=pal["panel"], insertbackground=pal["bright"])
        for child in self.win.winfo_children():
            self._recolor(child)

    def _recolor(self, widget):
        if isinstance(widget, tk.Button):
            accent = widget is self.send_btn
            widget.configure(bg=self.pal["ring"] if accent else self.pal["panel"], fg="#e6fbff",
                             activebackground=self.pal["core"], activeforeground=self.pal["dark"])
        for child in widget.winfo_children():
            self._recolor(child)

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
        self._append("You", text, "user")

    def show_reply(self, text):
        self._append(persona_name(self.app.cfg), text, "assistant")
        self.set_busy(False)

    def show_error(self, message):
        self._append("Jarvis", "Problem: " + str(message), "system")
        self.set_busy(False)

    def show_status(self, text):
        try:
            self.status_label.config(text=str(text)[:80])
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
        self.show_status("Real-time voice is off." if running else "Real-time voice is on. Say stop to stop.")

    def stop(self):
        self.app.cancel_running()
        self.show_status("Stopped.")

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
                self.show_status("Live voice is on. Talk over Jarvis. Say stop to stop.")
            else:
                self.show_status({
                    "idle": "Tap the character or Talk to speak", "listening": "Listening...", "thinking": "Thinking...",
                    "working": "Working...", "speaking": "Speaking... (talk to interrupt)",
                }.get(state, "Ready"))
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
        t = self.phase
        size = 190.0
        cx = size / 2.0
        cy = size / 2.0 + math.sin(t * 0.8) * 2.5
        c.create_oval(cx - 63, cy - 63, cx + 63, cy + 63, fill=pal["panel"], outline=ring, width=1)
        c.create_oval(cx - 78, cy - 78, cx + 78, cy + 78, outline=ring, width=1)
        fast = state in ("thinking", "working")
        rot = t * (1.1 if fast else 0.35)
        for i in range(36):
            a = rot + i * (2.0 * math.pi / 36)
            lit = (i + int(t)) % 4 == 0
            r_out, r_in = 69.0, (59.0 if lit else 64.0)
            c.create_line(cx + math.cos(a) * r_out, cy + math.sin(a) * r_out,
                          cx + math.cos(a) * r_in, cy + math.sin(a) * r_in,
                          fill=bright if lit else ring, width=2 if lit else 1)
        pulse = math.sin(t * 2.2) * 2.5
        radius = 15.0 + (3.0 if state == "speaking" else 0.0) + math.sin(t * 3.0) * 2.0
        rot_deg = (rot * 57.2958) % 360
        for i in range(3):
            c.create_arc(cx - 50, cy - 50, cx + 50, cy + 50, start=(rot_deg + i * 120) % 360,
                         extent=56, style="arc", outline=core, width=4)
        c.create_oval(cx - 34 - pulse, cy - 34 - pulse, cx + 34 + pulse, cy + 34 + pulse,
                      outline=bright, width=2)
        c.create_oval(cx - 22, cy - 22, cx + 22, cy + 22, outline=ring, width=2)
        c.create_oval(cx - radius - 4, cy - radius - 4, cx + radius + 4, cy + radius + 4,
                      fill=ring, outline="")
        c.create_oval(cx - radius, cy - radius, cx + radius, cy + radius, fill=core, outline="")
        c.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill="#ffffff", outline="")
        if state == "listening":
            for k in range(2):
                rr = 44.0 + ((t * 1.3 + k * 0.5) % 1.0) * 24.0
                c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, outline=bright, width=1)
        elif state == "speaking":
            for i in range(9):
                level = abs(math.sin(t * 2.0 + i * 0.8))
                x = cx - 42 + i * 10
                h = 5 + level * 24
                c.create_line(x, cy + 12, x, cy + 12 - h, fill=bright if i % 2 == 0 else core,
                              width=3, capstyle="round")
        elif state in ("thinking", "working"):
            for i in range(4):
                a = t * (2.6 if state == "thinking" else 1.7) + i * (2.0 * math.pi / 4.0)
                px, py = cx + math.cos(a) * 42.0, cy + math.sin(a) * 42.0
                c.create_oval(px - 3, py - 3, px + 3, py + 3, fill=bright, outline="")

    def close(self):
        self._alive = False
        try:
            self.app.jarvis_win = None
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass
