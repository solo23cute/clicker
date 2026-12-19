"""A Jarvis-style arc reactor orb that floats beside the mouse and shows what Clicker is doing."""

import math
import tkinter as tk

from . import theme
from .overlay import TRANSPARENT, make_click_through
from .screen import cursor_pos, virtual_screen

SIZE = 104
OFFSET_X = 44
OFFSET_Y = 36

STATE_COLORS = {
    "idle": "#22d3ee",
    "listening": "#34d399",
    "thinking": "#818cf8",
    "working": "#f5c15c",
    "speaking": "#38bdf8",
}

STATE_RINGS = {
    "idle": "#0e7490",
    "listening": "#0f766e",
    "thinking": "#4338ca",
    "working": "#b45309",
    "speaking": "#0369a1",
}

STATE_BRIGHT = {
    "idle": "#a5f3fc",
    "listening": "#a7f3d0",
    "thinking": "#c7d2fe",
    "working": "#fde68a",
    "speaking": "#e0f2fe",
}

PLATE = "#04121f"


class DesktopPet:
    """A glowing Jarvis arc reactor orb with HUD rings and voice waves."""

    def __init__(self, root, enabled=True):
        self.root = root
        self.enabled = enabled
        self.state = "idle"
        self.phase = 0.0
        self.x = None
        self.y = None
        self.visible = False
        self.alive = True
        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=TRANSPARENT)
        try:
            self.win.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass
        self.canvas = tk.Canvas(self.win, width=SIZE, height=SIZE, bg=TRANSPARENT,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        make_click_through(self.win)
        self.tick()

    def set_state(self, state):
        self.state = state if state in STATE_COLORS else "idle"

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        if not self.enabled:
            self.hide()

    def hide(self):
        if self.visible:
            self.visible = False
            try:
                self.win.withdraw()
            except Exception:
                pass

    def tick(self):
        if not self.alive:
            return
        try:
            if not self.enabled:
                self.hide()
            else:
                self.update_position()
                self.draw()
        except Exception:
            pass
        try:
            self.root.after(45, self.tick)
        except Exception:
            pass

    def update_position(self):
        vx, vy, vw, vh = virtual_screen()
        cx, cy = cursor_pos()
        tx = max(vx, min(vx + vw - SIZE, cx + OFFSET_X))
        ty = max(vy, min(vy + vh - SIZE, cy + OFFSET_Y))
        if self.x is None:
            self.x, self.y = float(tx), float(ty)
        else:
            self.x += (tx - self.x) * 0.22
            self.y += (ty - self.y) * 0.22
        px, py = int(self.x), int(self.y)
        self.win.geometry("%dx%d+%d+%d" % (SIZE, SIZE, px, py))
        if not self.visible:
            self.visible = True
            self.win.deiconify()
            self.win.lift()
            self.win.attributes("-topmost", True)
            make_click_through(self.win)

    def draw(self):
        self.phase += 0.16
        canvas = self.canvas
        canvas.delete("all")
        st = self.state if self.state in STATE_COLORS else "idle"
        pal = theme.palette()
        core, ring, bright = pal["core"], pal["ring"], pal["bright"]
        plate = pal["dark"]
        if st == "listening":
            core, ring, bright = "#34d399", "#047857", "#a7f3d0"
        elif st == "thinking":
            core, ring, bright = "#818cf8", "#4338ca", "#c7d2fe"
        elif st == "working":
            core, ring, bright = pal["gold"], pal["ring"], pal["bright"]
        t = self.phase
        cx = SIZE / 2.0
        cy = SIZE / 2.0 + math.sin(t * 0.8) * 2.0

        # Dark glass plate behind the HUD so the rings stay crisp on any screen.
        canvas.create_oval(cx - 33, cy - 33, cx + 33, cy + 33, fill=plate, outline=ring, width=1)
        canvas.create_oval(cx - 45, cy - 45, cx + 45, cy + 45, outline=ring, width=1)

        # Rotating HUD tick ring.
        fast = st in ("thinking", "working")
        rot = t * (1.1 if fast else 0.35)
        ticks = 32
        for i in range(ticks):
            a = rot + i * (2.0 * math.pi / ticks)
            lit = (i + int(t * 1.0)) % 4 == 0
            r_out = 40.0
            r_in = 34.0 if lit else 37.0
            canvas.create_line(
                cx + math.cos(a) * r_out, cy + math.sin(a) * r_out,
                cx + math.cos(a) * r_in, cy + math.sin(a) * r_in,
                fill=bright if lit else ring, width=2 if lit else 1,
            )

        # Three rotating HUD arcs around the core.
        rot_deg = (rot * 57.2958) % 360
        for i in range(3):
            canvas.create_arc(cx - 29, cy - 29, cx + 29, cy + 29,
                              start=(rot_deg + i * 120) % 360, extent=56,
                              style="arc", outline=core, width=3)

        # Pulsing inner rings.
        pulse = math.sin(t * 2.2) * 1.5
        canvas.create_oval(cx - 21 - pulse, cy - 21 - pulse, cx + 21 + pulse, cy + 21 + pulse,
                           outline=bright, width=2)
        canvas.create_oval(cx - 14, cy - 14, cx + 14, cy + 14, outline=ring, width=2)

        # Glowing reactor core.
        beat = 1.6 if st == "speaking" else 0.0
        cr = 8.0 + beat + math.sin(t * 3.0) * 1.2
        canvas.create_oval(cx - cr - 3, cy - cr - 3, cx + cr + 3, cy + cr + 3, fill=ring, outline="")
        canvas.create_oval(cx - cr, cy - cr, cx + cr, cy + cr, fill=core, outline="")
        canvas.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill="#ffffff", outline="")

        if st == "listening":
            # Expanding sonar rings: Clicker is hearing you.
            for k in range(2):
                rr = 30.0 + ((t * 1.3 + k * 0.5) % 1.0) * 15.0
                canvas.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, outline=bright, width=1)
            self._voice_bars(canvas, cx, core, bright, t, rows=1)
        elif st == "speaking":
            self._voice_bars(canvas, cx, core, bright, t, rows=2)
        elif st in ("thinking", "working"):
            # Little orbiting sparks: data is moving.
            speed = 2.6 if st == "thinking" else 1.7
            for i in range(3):
                a = t * speed + i * (2.0 * math.pi / 3.0)
                px = cx + math.cos(a) * 24.0
                py = cy + math.sin(a) * 24.0
                canvas.create_oval(px - 2.4, py - 2.4, px + 2.4, py + 2.4, fill=bright, outline="")

    def _voice_bars(self, canvas, cx, core, bright, t, rows=1):
        """Small animated sound bars under the orb: the voice of Clicker."""
        base_y = SIZE - 7
        count = 9
        gap = 6.0
        start_x = cx - (count - 1) * gap / 2.0
        for row in range(rows):
            y0 = base_y - row * 5
            for i in range(count):
                wobble = abs(math.sin(t * (1.9 + row * 0.4) + i * 0.85 + row))
                h = 2.0 + wobble * (9.0 - row * 2.0)
                canvas.create_line(start_x + i * gap, y0, start_x + i * gap, y0 - h,
                                   fill=bright if row == 0 else core, width=2, capstyle="round")
