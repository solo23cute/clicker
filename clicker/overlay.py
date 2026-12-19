"""A full-screen, click-through overlay that draws the answer and arrows."""

import ctypes
import math
import traceback
import tkinter as tk
from tkinter import font as tkfont

from .prompt import to_screen
from .screen import cursor_pos, monitor_for_point, virtual_screen

TRANSPARENT = "#010203"
ACCENT = "#22d3ee"
ACCENT_LIGHT = "#a5f3fc"
ACCENT_DIM = "#0e7490"
GOLD = "#f5c15c"
CARD_BG = "#04121f"
CARD_EDGE = "#0b2b3f"
TEXT_FG = "#e6fbff"
HINT_FG = "#7dd3fc"


def apply_theme(pal):
    """Recolor the HUD (cards, marks, progress bar) to match a theme palette."""
    global ACCENT, ACCENT_LIGHT, ACCENT_DIM, GOLD, CARD_BG, CARD_EDGE, TEXT_FG, HINT_FG
    ACCENT = pal.get("core", ACCENT)
    ACCENT_LIGHT = pal.get("bright", ACCENT_LIGHT)
    ACCENT_DIM = pal.get("ring", ACCENT_DIM)
    GOLD = pal.get("gold", GOLD)
    CARD_BG = pal.get("dark", CARD_BG)
    CARD_EDGE = pal.get("edge", CARD_EDGE)
    TEXT_FG = "#e6fbff"
    HINT_FG = pal.get("bright", HINT_FG)


def make_click_through(win):
    """Let mouse clicks pass through a Tk toplevel, and never steal focus."""
    try:
        win.update_idletasks()
        user32 = ctypes.windll.user32
        user32.GetParent.argtypes = [ctypes.c_void_p]
        user32.GetParent.restype = ctypes.c_void_p
        user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
        user32.SetWindowLongW.restype = ctypes.c_long
        parent = user32.GetParent(ctypes.c_void_p(win.winfo_id()))
        hwnd = int(parent) if parent else win.winfo_id()
        gwl_exstyle = -20
        ws_ex_layered = 0x80000
        ws_ex_transparent = 0x20
        ws_ex_noactivate = 0x08000000
        ws_ex_toolwindow = 0x80
        style = user32.GetWindowLongW(ctypes.c_void_p(hwnd), gwl_exstyle)
        user32.SetWindowLongW(
            ctypes.c_void_p(hwnd),
            gwl_exstyle,
            style | ws_ex_layered | ws_ex_transparent | ws_ex_noactivate | ws_ex_toolwindow,
        )
    except Exception:
        pass


def _rounded_rect(canvas, x1, y1, x2, y2, radius, **kwargs):
    radius = max(0, min(radius, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    points = [
        x1 + radius, y1,
        x2 - radius, y1,
        x2, y1,
        x2, y1 + radius,
        x2, y2 - radius,
        x2, y2,
        x2 - radius, y2,
        x1 + radius, y2,
        x1, y2,
        x1, y2 - radius,
        x1, y1 + radius,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=12, **kwargs)


class LiveBar:
    """Skydive-style progress bar at the top of the screen while Clicker works."""

    W = 560
    H = 48

    def __init__(self, root):
        self.root = root
        self.visible = False
        self.text = "Working"
        self.speaker = "Clicker"
        self.phase = 0.0
        self.font = tkfont.Font(family="Segoe UI", size=-12, weight="bold")
        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=TRANSPARENT)
        try:
            self.win.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass
        self.canvas = tk.Canvas(self.win, width=self.W, height=self.H, bg=TRANSPARENT,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        make_click_through(self.win)
        self._timer()

    def show(self, text=None):
        if text is not None:
            self.text = str(text)
        try:
            vx, vy, vw, vh = virtual_screen()
            x = vx + max(0, (vw - self.W) // 2)
            y = vy + 10
            self.win.geometry("%dx%d+%d+%d" % (self.W, self.H, int(x), int(y)))
            if not self.visible:
                self.visible = True
                self.win.deiconify()
                self.win.lift()
                self.win.attributes("-topmost", True)
                make_click_through(self.win)
            self.draw()
        except Exception:
            traceback.print_exc()

    def hide(self):
        self.visible = False
        try:
            self.win.withdraw()
        except Exception:
            pass

    def _timer(self):
        try:
            if self.visible:
                self.phase += 0.25
                self.draw()
            self.root.after(90, self._timer)
        except Exception:
            pass

    def draw(self):
        try:
            canvas = self.canvas
            canvas.delete("all")
            dots = "." * (1 + int(self.phase) % 3)
            voice = self._voice_bars()
            text = (self.speaker or "Clicker").upper() + "  \u25b8  " + (self.text or "Working")[:58] + dots
            width = min(self.W - 8, self.font.measure(text) + 64)
            x0 = (self.W - width) / 2.0
            _rounded_rect(canvas, x0, 3, x0 + width, self.H - 4, 18,
                          fill=CARD_BG, outline=ACCENT, width=2)
            _rounded_rect(canvas, x0 + 4, 7, x0 + width - 4, self.H - 8, 14,
                          fill="", outline=CARD_EDGE, width=1)
            # HUD corner ticks
            canvas.create_line(x0 + 10, 8, x0 + 24, 8, fill=GOLD, width=2)
            canvas.create_line(x0 + width - 24, self.H - 9, x0 + width - 10, self.H - 9, fill=GOLD, width=2)
            voice(canvas, x0 + 14, 24, self.phase)
            canvas.create_text(x0 + 56, 24, text=text, anchor="w", fill=TEXT_FG, font=self.font)
        except Exception:
            pass

    def _voice_bars(self):
        """Return a painter for the small talking equalizer inside the bar."""
        def paint(canvas, left, mid, phase):
            for i in range(5):
                level = abs(math.sin(phase * 1.5 + i * 0.8))
                h = 4 + level * 12
                y = mid + 7
                canvas.create_line(left + i * 7, y, left + i * 7, y - h,
                                   fill=ACCENT_LIGHT if i % 2 == 0 else ACCENT,
                                   width=3, capstyle="round")
        return paint


class Overlay:
    """One transparent window over all monitors. Clicks pass through it."""

    def __init__(self, root):
        self.root = root
        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=TRANSPARENT)
        try:
            self.win.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass
        self.canvas = tk.Canvas(self.win, bg=TRANSPARENT, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.visible = False
        self.speaker = "Clicker"
        self.marks = []
        self.body_font = tkfont.Font(family="Segoe UI", size=-15)
        self.body_small_font = tkfont.Font(family="Segoe UI", size=-13)
        self.small_font = tkfont.Font(family="Segoe UI", size=-11)
        self.label_font = tkfont.Font(family="Segoe UI", size=-13, weight="bold")
        make_click_through(self.win)

    def show(self, text, points):
        """Draw the answer card and the point markers. points may be empty."""
        self.marks = []
        try:
            vx, vy, vw, vh = virtual_screen()
            cx, cy = cursor_pos()
            self.win.geometry("%dx%d+%d+%d" % (vw, vh, vx, vy))
            self.canvas.configure(width=vw, height=vh)
            self.canvas.delete("all")
            self.win.deiconify()
            self.win.lift()
            self.win.attributes("-topmost", True)
            make_click_through(self.win)
            self._draw_card(text, vx, vy, vw, vh, cx, cy)
            for point in points or []:
                sx, sy = to_screen(point["x"], point["y"], (vx, vy, vw, vh))
                self._draw_point(sx - vx, sy - vy, point.get("label", ""), vw, vh)
            self.win.update_idletasks()
            self.visible = True
        except Exception:
            traceback.print_exc()

    def show_marks(self, marks):
        """Draw Skydive-style annotations on the screen. marks use the 0..1000 scale."""
        try:
            self.marks = [m for m in (marks or []) if isinstance(m, dict)][:12]
            vx, vy, vw, vh = virtual_screen()
            self.win.geometry("%dx%d+%d+%d" % (vw, vh, vx, vy))
            self.canvas.configure(width=vw, height=vh)
            self.canvas.delete("all")
            self.win.deiconify()
            self.win.lift()
            self.win.attributes("-topmost", True)
            make_click_through(self.win)
            for mark in self.marks:
                self._draw_mark(mark, vx, vy, vw, vh)
            self.win.update_idletasks()
            self.visible = True
        except Exception:
            traceback.print_exc()

    def clear_marks(self):
        self.marks = []
        self.hide()

    def hide(self):
        self.visible = False
        try:
            self.win.withdraw()
            self.canvas.delete("all")
        except Exception:
            pass

    def _mark_point(self, mark, key_x, key_y, vx, vy, vw, vh):
        sx, sy = to_screen(float(mark.get(key_x, 500)), float(mark.get(key_y, 500)), (vx, vy, vw, vh))
        return sx - vx, sy - vy

    def _mark_color(self, mark):
        colors = {
            "blue": ACCENT, "green": "#22c55e", "red": "#ef4444",
            "amber": "#f59e0b", "violet": "#a855f7", "white": "#f8fafc",
        }
        return colors.get(str(mark.get("color", "blue")).strip().lower(), ACCENT)

    def _draw_pill(self, lx, ly, label, color):
        label = str(label or "").strip()
        if not label:
            return
        if len(label) > 46:
            label = label[:45].rstrip() + "\u2026"
        text_w = self.label_font.measure(label)
        text_h = self.label_font.metrics("linespace")
        pill_w = text_w + 18
        pill_h = text_h + 10
        px = lx - pill_w / 2.0
        py = ly - pill_h - 4
        px = max(8, min(px, virtual_screen()[2] - pill_w - 8))
        py = max(8, py)
        _rounded_rect(self.canvas, px, py, px + pill_w, py + pill_h, 8, fill=color, outline="")
        self.canvas.create_text(px + pill_w / 2.0, py + pill_h / 2.0, text=label,
                                font=self.label_font, fill="#ffffff", anchor="center")

    def _draw_mark(self, mark, vx, vy, vw, vh):
        canvas = self.canvas
        kind = str(mark.get("type", "circle")).strip().lower()
        color = self._mark_color(mark)
        label = mark.get("label", "") or mark.get("text", "")
        if kind == "circle":
            lx, ly = self._mark_point(mark, "x", "y", vx, vy, vw, vh)
            radius = float(mark.get("radius", 3.2)) / 1000.0 * min(vw, vh)
            radius = max(18.0, min(radius, min(vw, vh) * 0.4))
            canvas.create_oval(lx - radius, ly - radius, lx + radius, ly + radius, outline=color, width=4)
            canvas.create_oval(lx - radius - 6, ly - radius - 6, lx + radius + 6, ly + radius + 6,
                               outline=color, width=2)
            self._draw_pill(lx, ly - radius - 6, label, color)
        elif kind == "box":
            x1, y1 = self._mark_point(mark, "x1", "y1", vx, vy, vw, vh)
            x2, y2 = self._mark_point(mark, "x2", "y2", vx, vy, vw, vh)
            left, right = min(x1, x2), max(x1, x2)
            top, bottom = min(y1, y2), max(y1, y2)
            _rounded_rect(canvas, left, top, right, bottom, 10, outline=color, width=4, fill="")
            self._draw_pill((left + right) / 2.0, top - 4, label, color)
        elif kind in ("arrow", "line"):
            x1, y1 = self._mark_point(mark, "x1", "y1", vx, vy, vw, vh)
            x2, y2 = self._mark_point(mark, "x2", "y2", vx, vy, vw, vh)
            if kind == "arrow":
                canvas.create_line(x1, y1, x2, y2, fill=color, width=5, arrow="last",
                                   arrowshape=(16, 20, 8), capstyle="round")
            else:
                canvas.create_line(x1, y1, x2, y2, fill=color, width=4, capstyle="round")
            self._draw_pill(x2, y2 - 6, label, color)
        elif kind == "text":
            lx, ly = self._mark_point(mark, "x", "y", vx, vy, vw, vh)
            self._draw_pill(lx, ly + 16, str(mark.get("text", ""))[:120], color)

    def _draw_card(self, text, vx, vy, vw, vh, cursor_x, cursor_y):
        canvas = self.canvas
        text = (text or "").strip() or "..."
        pad = 16
        wrap = min(520, max(220, vw - 80))
        txt = canvas.create_text(
            -6000, -6000, text=text, font=self.body_font, fill=TEXT_FG,
            anchor="nw", justify="left", width=wrap,
        )
        x1, y1, x2, y2 = canvas.bbox(txt)
        text_w, text_h = x2 - x1, y2 - y1
        if text_h > vh - 150:
            canvas.itemconfigure(txt, font=self.body_small_font)
            x1, y1, x2, y2 = canvas.bbox(txt)
            text_w, text_h = x2 - x1, y2 - y1
        hint = "Esc closes \u00b7 Clicker"
        header = (self.speaker or "Clicker").upper() + "  //  SCREEN"
        head_w = self.small_font.measure(header) + 24
        hint_w = self.small_font.measure(hint)
        card_w = max(text_w, hint_w, head_w, 220) + pad * 2
        card_h = text_h + pad * 2 + 42
        card_w = min(card_w, vw - 24)
        card_h = min(card_h, vh - 24)

        mx, my, mw, mh = monitor_for_point(cursor_x, cursor_y)
        local_x = cursor_x - vx
        local_y = cursor_y - vy
        x = local_x - card_w / 2.0
        y = local_y + 28
        if y + card_h > (my - vy) + mh - 12:
            y = local_y - 28 - card_h
        x = max((mx - vx) + 12, min(x, (mx - vx) + mw - card_w - 12))
        y = max((my - vy) + 12, min(y, (my - vy) + mh - card_h - 12))
        x, y = int(x), int(y)

        _rounded_rect(canvas, x + 4, y + 5, x + card_w + 4, y + card_h + 5, 14,
                      fill="#000000", outline="", stipple="gray50")
        _rounded_rect(canvas, x, y, x + card_w, y + card_h, 14,
                      fill=CARD_BG, outline=ACCENT, width=2)
        _rounded_rect(canvas, x + 5, y + 5, x + card_w - 5, y + card_h - 5, 10,
                      fill="", outline=CARD_EDGE, width=1)
        # HUD corner brackets
        for cx0, cy0, sx, sy in ((x + 6, y + 6, 1, 1), (x + card_w - 6, y + 6, -1, 1),
                                 (x + 6, y + card_h - 6, 1, -1), (x + card_w - 6, y + card_h - 6, -1, -1)):
            canvas.create_line(cx0, cy0, cx0 + sx * 18, cy0, fill=GOLD, width=2)
            canvas.create_line(cx0, cy0, cx0, cy0 + sy * 18, fill=GOLD, width=2)
        canvas.create_text(x + pad, y + 12, text=header, font=self.small_font,
                           fill=GOLD, anchor="nw")
        canvas.create_line(x + pad, y + 27, x + card_w - pad, y + 27, fill=CARD_EDGE, width=1)
        canvas.coords(txt, x + pad + 4, y + pad + 24)
        canvas.create_line(x + 8, y + 34, x + 8, y + card_h - 22, fill=ACCENT, width=4)
        canvas.create_text(x + card_w - pad, y + card_h - 14, text=hint,
                           font=self.small_font, fill=HINT_FG, anchor="se")

    def _draw_point(self, lx, ly, label, vw, vh):
        canvas = self.canvas
        radius = 22
        canvas.create_oval(lx - radius, ly - radius, lx + radius, ly + radius,
                           outline=ACCENT_LIGHT, width=2)
        canvas.create_oval(lx - radius + 4, ly - radius + 4, lx + radius - 4, ly + radius - 4,
                           outline=ACCENT, width=4)
        canvas.create_oval(lx - 5, ly - 5, lx + 5, ly + 5, fill="#ffffff", outline=ACCENT, width=2)
        ax = -1 if lx > vw / 2.0 else 1
        ay = -1 if ly > vh / 2.0 else 1
        canvas.create_line(
            lx + ax * 68, ly + ay * 68, lx + ax * (radius + 2), ly + ay * (radius + 2),
            fill=ACCENT, width=5, arrow="last", arrowshape=(16, 20, 8), capstyle="round",
        )
        label = (label or "").strip()
        if not label:
            return
        if len(label) > 36:
            label = label[:35].rstrip() + "\u2026"
        text_w = self.label_font.measure(label)
        text_h = self.label_font.metrics("linespace")
        pill_w = text_w + 18
        pill_h = text_h + 10
        px = lx - pill_w / 2.0
        py = ly - radius - pill_h - 10
        if py < 8:
            py = ly + radius + 10
        px = max(8, min(px, vw - pill_w - 8))
        py = max(8, min(py, vh - pill_h - 8))
        _rounded_rect(canvas, px, py, px + pill_w, py + pill_h, 8, fill=ACCENT, outline="")
        canvas.create_text(px + pill_w / 2.0, py + pill_h / 2.0, text=label,
                           font=self.label_font, fill="#ffffff", anchor="center")
