"""The Clicker panel: recent activity, reminders and scheduled tasks, memory."""

import os
import tkinter as tk
from tkinter import messagebox

from . import agents, homekit, memory, streamer, suggestions, workflows
from .config import output_dir

BG = "#04121f"
PANEL = "#0b1f33"
TEXT = "#e6fbff"
BLUE = "#0e7490"
ACCENT = "#22d3ee"
GOLD = "#f5c15c"


def apply_theme(pal=None):
    """Use a theme palette for the next panel window that opens."""
    global BG, PANEL, TEXT, BLUE, ACCENT, GOLD
    if pal is None:
        from . import theme
        pal = theme.palette()
    BG = pal.get("dark", BG)
    PANEL = pal.get("panel", PANEL)
    TEXT = "#e6fbff"
    BLUE = pal.get("ring", BLUE)
    ACCENT = pal.get("core", ACCENT)
    GOLD = pal.get("gold", GOLD)

ACCENT_CHOICES = ("blue #22d3ee", "green #22c55e", "pink #f472b6", "violet #a855f7", "orange #fb923c", "teal #14b8a6")
GAME_CHOICES = ("platformer", "shooter", "3d_collect", "breakout", "runner", "memory")
ART_CHOICES = ("poster", "card", "landing", "logo")


class PanelWindow:
    """A window with Home, Reminders and Memory pages, like the Roamies panel."""

    def __init__(self, app):
        self.app = app
        self.reminders = []
        self.workflows = []
        self.facts = []
        self.skills = []
        self.agents = []
        self.suggestions = []
        self.win = tk.Toplevel(app.root)
        self.win.title("Clicker Panel")
        self.win.configure(bg=BG)
        self.win.geometry("760x680")
        self.win.minsize(640, 520)
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        header = tk.Frame(self.win, bg=BG)
        header.pack(fill="x", padx=14, pady=(12, 4))
        tk.Label(header, text="C L I C K E R", bg=BG, fg=ACCENT, font=("Segoe UI", -20, "bold")).pack(side="left")
        self._btn(header, "Quit", app.quit_app).pack(side="right", padx=3)
        self._btn(header, "Settings", lambda: app.open_settings()).pack(side="right", padx=3)
        self._btn(header, "Jarvis", lambda: app.open_jarvis()).pack(side="right", padx=3)
        self._btn(header, "Ask Clicker", app.open_bar).pack(side="right", padx=3)

        tk.Frame(self.win, bg=ACCENT, height=2).pack(fill="x", padx=16, pady=(4, 4))
        tk.Label(self.win, text="Jarvis-style console: what you did, what it remembers, and what is planned.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=16)

        tabs = tk.Frame(self.win, bg=BG)
        tabs.pack(fill="x", padx=14, pady=(8, 0))
        self.tab_buttons = {}
        for name in ("Home", "Reminders", "Workflows", "Agents", "Suggestions", "Memory", "Skills", "Create", "Stream"):
            button = tk.Button(
                tabs, text=name, command=lambda n=name: self.show_tab(n), bg=PANEL, fg=TEXT,
                activebackground="#22d3ee", activeforeground="#ffffff", relief="flat", bd=0,
                font=("Segoe UI", -11, "bold"), padx=7, pady=6, cursor="hand2", highlightthickness=0,
            )
            button.pack(side="left", padx=(0, 5))
            self.tab_buttons[name] = button

        self.content = tk.Frame(self.win, bg=BG)
        self.content.pack(fill="both", expand=True, padx=14, pady=10)

        # Home page
        self.home_page = tk.Frame(self.content, bg=BG)
        home_bar = tk.Frame(self.home_page, bg=BG)
        home_bar.pack(fill="x", pady=(0, 8))
        self._btn(home_bar, "Brief me", self.brief_me).pack(side="left", padx=(0, 4))
        self._btn(home_bar, "Smart home", self.smart_home_settings).pack(side="left", padx=4)
        self._btn(home_bar, "Notes & meetings", self.notes_click).pack(side="left", padx=4)
        self._btn(home_bar, "What can you do?", self.what_can_you_do).pack(side="left", padx=4)

        quick = tk.Frame(self.home_page, bg=BG)
        quick.pack(fill="x", pady=(0, 8))
        left = tk.Frame(quick, bg=BG)
        left.pack(side="left", fill="both", expand=True, padx=(0, 4))
        tk.Label(left, text="Named agents", bg=BG, fg=ACCENT, font=("Segoe UI", -11, "bold")).pack(anchor="w")
        self.home_agents_list = tk.Listbox(left, height=3, bg=PANEL, fg=TEXT, relief="flat",
                                           font=("Segoe UI", -10), selectbackground="#22d3ee",
                                           highlightthickness=0, activestyle="none", exportselection=False)
        self.home_agents_list.pack(fill="x")
        self.home_agents_list.bind("<Double-Button-1>", lambda _e: self.ask_agent_click(self._selected_agent(self.home_agents_list)))
        arow_home = tk.Frame(left, bg=BG)
        arow_home.pack(fill="x", pady=(4, 0))
        self._small_btn(arow_home, "New agent", self.new_agent_click).pack(side="left", padx=(0, 4))
        self._small_btn(arow_home, "Ask", lambda: self.ask_agent_click(self._selected_agent(self.home_agents_list))).pack(side="left", padx=(0, 4))
        self._small_btn(arow_home, "Remember", lambda: self.remember_agent_click(self._selected_agent(self.home_agents_list))).pack(side="left", padx=(0, 4))
        self._small_btn(arow_home, "More", lambda: self.show_tab("Agents")).pack(side="left")
        right = tk.Frame(quick, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(4, 0))
        tk.Label(right, text="Suggestions", bg=BG, fg=ACCENT, font=("Segoe UI", -11, "bold")).pack(anchor="w")
        self.home_suggestions_list = tk.Listbox(right, height=3, bg=PANEL, fg=TEXT, relief="flat",
                                                font=("Segoe UI", -10), selectbackground="#22d3ee",
                                                highlightthickness=0, activestyle="none", exportselection=False)
        self.home_suggestions_list.pack(fill="x")
        self.home_suggestions_list.bind("<Double-Button-1>", lambda _e: self.do_suggestion(self._selected_suggestion(self.home_suggestions_list)))
        srow_home = tk.Frame(right, bg=BG)
        srow_home.pack(fill="x", pady=(4, 0))
        self._small_btn(srow_home, "Do it", lambda: self.do_suggestion(self._selected_suggestion(self.home_suggestions_list))).pack(side="left", padx=(0, 4))
        self._small_btn(srow_home, "Adjust", lambda: self.adjust_suggestion(self._selected_suggestion(self.home_suggestions_list))).pack(side="left", padx=(0, 4))
        self._small_btn(srow_home, "Dismiss", lambda: self.dismiss_suggestion(self._selected_suggestion(self.home_suggestions_list))).pack(side="left", padx=(0, 4))
        self._small_btn(srow_home, "Refresh", self.refresh).pack(side="left")

        self.home_text = tk.Text(self.home_page, bg=PANEL, fg=TEXT, relief="flat", wrap="word",
                                 font=("Segoe UI", -11), highlightthickness=0, padx=10, pady=8)
        self.home_text.pack(fill="both", expand=True)

        # Reminders page
        self.rem_page = tk.Frame(self.content, bg=BG)
        self.rem_list = tk.Listbox(self.rem_page, bg=PANEL, fg=TEXT, relief="flat",
                                   font=("Segoe UI", -11), selectbackground="#22d3ee",
                                   highlightthickness=0, activestyle="none")
        self.rem_list.pack(fill="both", expand=True)
        row = tk.Frame(self.rem_page, bg=BG)
        row.pack(fill="x", pady=(8, 0))
        tk.Label(row, text='Set a daily task that Clicker does by itself, or ask Clicker: "Every weekday at 8, sum up my tasks".',
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=390, justify="left").pack(side="left")
        self._btn(row, "Delete", self.delete_reminder).pack(side="right", padx=2)
        self._btn(row, "Done", self.done_reminder).pack(side="right", padx=2)
        self._btn(row, "Result", self.show_reminder_result).pack(side="right", padx=2)
        self._btn(row, "Run now", self.run_reminder).pack(side="right", padx=2)
        self._btn(row, "New task", self.new_reminder).pack(side="right", padx=2)

        # Workflows page
        self.wf_page = tk.Frame(self.content, bg=BG)
        self.wf_list = tk.Listbox(self.wf_page, bg=PANEL, fg=TEXT, relief="flat",
                                  font=("Segoe UI", -11), selectbackground="#22d3ee",
                                  highlightthickness=0, activestyle="none")
        self.wf_list.pack(fill="both", expand=True)
        wrow = tk.Frame(self.wf_page, bg=BG)
        wrow.pack(fill="x", pady=(8, 0))
        tk.Label(wrow, text="Several workflows can be active at once. They take turns, one round each.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=280, justify="left").pack(side="left")
        self._btn(wrow, "Delete", self.delete_workflow).pack(side="right", padx=2)
        self._btn(wrow, "Result", self.show_workflow_result).pack(side="right", padx=2)
        self._btn(wrow, "Stop", self.stop_workflow).pack(side="right", padx=2)
        self._btn(wrow, "Pause", self.pause_workflow).pack(side="right", padx=2)
        self._btn(wrow, "Run / Resume", self.run_workflow).pack(side="right", padx=2)
        self._btn(wrow, "New workflow", self.new_workflow).pack(side="right", padx=2)

        # Memory page
        self.mem_page = tk.Frame(self.content, bg=BG)
        self.mem_list = tk.Listbox(self.mem_page, bg=PANEL, fg=TEXT, relief="flat",
                                   font=("Segoe UI", -11), selectbackground="#22d3ee",
                                   highlightthickness=0, activestyle="none")
        self.mem_list.pack(fill="both", expand=True)
        row2 = tk.Frame(self.mem_page, bg=BG)
        row2.pack(fill="x", pady=(8, 0))
        tk.Label(row2, text="Things you asked Clicker to remember. Select one and click Forget to remove it.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=430, justify="left").pack(side="left")
        self._btn(row2, "Forget", self.forget_fact).pack(side="right", padx=2)

        # Skills page
        self.skills_page = tk.Frame(self.content, bg=BG)
        self.skills_list = tk.Listbox(self.skills_page, bg=PANEL, fg=TEXT, relief="flat",
                                      font=("Segoe UI", -11), selectbackground="#22d3ee",
                                      highlightthickness=0, activestyle="none")
        self.skills_list.pack(fill="both", expand=True)
        row3 = tk.Frame(self.skills_page, bg=BG)
        row3.pack(fill="x", pady=(8, 0))
        tk.Label(row3, text='Teach Clicker a workflow: "Remember how to do this: open Notepad, type a note, save it on the Desktop".',
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=430, justify="left").pack(side="left")
        self._btn(row3, "Delete", self.delete_skill).pack(side="right", padx=2)

        # Agents page (HeyClicky Clickys style)
        self.agents_page = tk.Frame(self.content, bg=BG)
        tk.Label(self.agents_page, text="Named agents each keep their own instructions, memory, chat history and folder. Pick one and use the buttons below.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=700, justify="left").pack(anchor="w", pady=(0, 6))
        self.agents_list = tk.Listbox(self.agents_page, bg=PANEL, fg=TEXT, relief="flat",
                                      font=("Segoe UI", -11), selectbackground="#22d3ee",
                                      highlightthickness=0, activestyle="none")
        self.agents_list.pack(fill="both", expand=True)
        arow = tk.Frame(self.agents_page, bg=BG)
        arow.pack(fill="x", pady=(8, 0))
        tk.Label(arow, text="Ask opens the agent. Remember saves a fact. Folder opens its files.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=220, justify="left").pack(side="left")
        self._btn(arow, "Delete", self.delete_agent_click).pack(side="right", padx=2)
        self._btn(arow, "Folder", self.open_agent_folder).pack(side="right", padx=2)
        self._btn(arow, "Recall", self.show_agent_click).pack(side="right", padx=2)
        self._btn(arow, "Remember", self.remember_agent_click).pack(side="right", padx=2)
        self._btn(arow, "Ask", self.ask_agent_click).pack(side="right", padx=2)
        self._btn(arow, "New agent", self.new_agent_click).pack(side="right", padx=2)

        # Suggestions page (HeyClicky proactive suggestions)
        self.suggestions_page = tk.Frame(self.content, bg=BG)
        tk.Label(self.suggestions_page, text="Suggestions use today's schedule, reminders, unseen missed calls and recent notes. Pick one and click Do it, Adjust or Dismiss.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=700, justify="left").pack(anchor="w", pady=(0, 6))
        self.suggestions_list = tk.Listbox(self.suggestions_page, bg=PANEL, fg=TEXT, relief="flat",
                                           font=("Segoe UI", -11), selectbackground="#22d3ee",
                                           highlightthickness=0, activestyle="none")
        self.suggestions_list.pack(fill="both", expand=True)
        srow2 = tk.Frame(self.suggestions_page, bg=BG)
        srow2.pack(fill="x", pady=(8, 0))
        tk.Label(srow2, text="Do it starts the suggestion now. Adjust changes the plan first.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=240, justify="left").pack(side="left")
        self._btn(srow2, "Dismiss", self.dismiss_suggestion).pack(side="right", padx=2)
        self._btn(srow2, "Adjust", self.adjust_suggestion).pack(side="right", padx=2)
        self._btn(srow2, "Do it", self.do_suggestion).pack(side="right", padx=2)
        self._btn(srow2, "Refresh", self.refresh).pack(side="right", padx=2)
        self._btn(srow2, "Reset", self.reset_suggestions).pack(side="right", padx=2)

        self.create_page = self._build_create_page()

        # Stream page
        self.stream_page = tk.Frame(self.content, bg=BG)
        self.stream_text = tk.Text(self.stream_page, bg=PANEL, fg=TEXT, relief="flat", wrap="word",
                                   font=("Segoe UI", -11), highlightthickness=0, padx=10, pady=8)
        self.stream_text.pack(fill="both", expand=True)
        srow = tk.Frame(self.stream_page, bg=BG)
        srow.pack(fill="x", pady=(8, 0))
        tk.Label(srow, text='Tell Clicker your channel numbers in chat, then tap a button.',
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=250, justify="left").pack(side="left")
        self._btn(srow, "Ideas", lambda: self.app.submit_from_panel(
            "Give me stream content ideas that fit my streamer profile. Use streamer_coach with action ideas, then add your own ideas.")).pack(side="right", padx=2)
        self._btn(srow, "Quality tips", lambda: self.app.submit_from_panel(
            "Give me stream quality tips for OBS, bitrate, mic, camera and overlays to improve my stream. Use streamer_coach with action quality and tailor it to my profile.")).pack(side="right", padx=2)
        self._btn(srow, "Coach me", lambda: self.app.submit_from_panel(
            "Stream check: who am I as a streamer? Use streamer_coach with action review, be honest about my popularity, and give me a 7-day plan.")).pack(side="right", padx=2)

        self.show_tab("Home")
        self.refresh()

    def _safe_name(self, title, fallback):
        safe = "".join(ch for ch in title if ch.isalnum() or ch in " -_").strip().replace(" ", "_")
        return safe or fallback

    def _build_create_page(self):
        page = tk.Frame(self.content, bg=BG)
        tk.Label(page, text="Game Studio", bg=BG, fg=TEXT, font=("Segoe UI", -15, "bold")).pack(anchor="w")
        tk.Label(page, text="Pick a kind and name it, or write your idea exactly as you dream it. Clicker builds the game, opens it, zips it and shares it to your phone.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=620, justify="left").pack(anchor="w", pady=(0, 6))
        row = tk.Frame(page, bg=BG)
        row.pack(fill="x", pady=3)
        tk.Label(row, text="Kind", bg=BG, fg=TEXT, font=("Segoe UI", -11), width=7, anchor="w").pack(side="left")
        self.game_kind = tk.StringVar(value=GAME_CHOICES[0])
        tk.OptionMenu(row, self.game_kind, *GAME_CHOICES).pack(side="left")
        tk.Label(row, text="Title", bg=BG, fg=TEXT, font=("Segoe UI", -11)).pack(side="left", padx=(10, 4))
        self.game_title = tk.StringVar(value="")
        tk.Entry(row, textvariable=self.game_title, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=("Segoe UI", -11)).pack(side="left", fill="x", expand=True)
        tk.Label(row, text="Color", bg=BG, fg=TEXT, font=("Segoe UI", -11)).pack(side="left", padx=(10, 4))
        self.game_accent = tk.StringVar(value=ACCENT_CHOICES[0])
        tk.OptionMenu(row, self.game_accent, *ACCENT_CHOICES).pack(side="left")
        row2 = tk.Frame(page, bg=BG)
        row2.pack(fill="x", pady=3)
        tk.Label(row2, text="Your dream", bg=BG, fg=TEXT, font=("Segoe UI", -11), width=10, anchor="w").pack(side="left")
        self.game_idea = tk.StringVar(value="")
        tk.Entry(row2, textvariable=self.game_idea, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=("Segoe UI", -11)).pack(side="left", fill="x", expand=True)
        tk.Button(page, text="Make my game", command=self.make_game_click, bg="#0e7490", fg="#ffffff",
                  activebackground="#22d3ee", activeforeground="#ffffff", relief="flat", bd=0,
                  font=("Segoe UI", -12, "bold"), padx=16, pady=7, cursor="hand2", highlightthickness=0).pack(anchor="w", pady=(6, 12))

        tk.Frame(page, bg="#12324d", height=1).pack(fill="x", pady=(2, 10))
        tk.Label(page, text="Art and Design Studio", bg=BG, fg=TEXT, font=("Segoe UI", -15, "bold")).pack(anchor="w")
        tk.Label(page, text="Posters, cards, one-page websites and logos. Add a line of text, and Clicker makes it, opens it and zips it.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=620, justify="left").pack(anchor="w", pady=(0, 6))
        row3 = tk.Frame(page, bg=BG)
        row3.pack(fill="x", pady=3)
        tk.Label(row3, text="Kind", bg=BG, fg=TEXT, font=("Segoe UI", -11), width=7, anchor="w").pack(side="left")
        self.art_kind = tk.StringVar(value=ART_CHOICES[0])
        tk.OptionMenu(row3, self.art_kind, *ART_CHOICES).pack(side="left")
        tk.Label(row3, text="Title", bg=BG, fg=TEXT, font=("Segoe UI", -11)).pack(side="left", padx=(10, 4))
        self.art_title = tk.StringVar(value="")
        tk.Entry(row3, textvariable=self.art_title, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=("Segoe UI", -11)).pack(side="left", fill="x", expand=True)
        tk.Label(row3, text="Color", bg=BG, fg=TEXT, font=("Segoe UI", -11)).pack(side="left", padx=(10, 4))
        self.art_accent = tk.StringVar(value=ACCENT_CHOICES[0])
        tk.OptionMenu(row3, self.art_accent, *ACCENT_CHOICES).pack(side="left")
        row4 = tk.Frame(page, bg=BG)
        row4.pack(fill="x", pady=3)
        tk.Label(row4, text="Subtitle", bg=BG, fg=TEXT, font=("Segoe UI", -11), width=10, anchor="w").pack(side="left")
        self.art_sub = tk.StringVar(value="")
        tk.Entry(row4, textvariable=self.art_sub, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=("Segoe UI", -11)).pack(side="left", fill="x", expand=True)
        tk.Button(page, text="Make my art", command=self.make_art_click, bg="#0e7490", fg="#ffffff",
                  activebackground="#22d3ee", activeforeground="#ffffff", relief="flat", bd=0,
                  font=("Segoe UI", -12, "bold"), padx=16, pady=7, cursor="hand2", highlightthickness=0).pack(anchor="w", pady=(6, 8))

        tk.Frame(page, bg="#12324d", height=1).pack(fill="x", pady=(2, 8))
        tk.Label(page, text="Make it better", bg=BG, fg=TEXT, font=("Segoe UI", -15, "bold")).pack(anchor="w")
        row5 = tk.Frame(page, bg=BG)
        row5.pack(fill="x", pady=3)
        tk.Label(row5, text="Folder", bg=BG, fg=TEXT, font=("Segoe UI", -11), width=7, anchor="w").pack(side="left")
        self.improve_folder = tk.StringVar(value=self._latest_folder(self._games_dir()))
        tk.Entry(row5, textvariable=self.improve_folder, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=("Segoe UI", -11)).pack(side="left", fill="x", expand=True)
        tk.Button(row5, text="Improve it", command=self.improve_click, bg="#0e7490", fg="#ffffff",
                  activebackground="#22d3ee", activeforeground="#ffffff", relief="flat", bd=0,
                  font=("Segoe UI", -11, "bold"), padx=12, pady=5, cursor="hand2", highlightthickness=0).pack(side="left", padx=(8, 0))
        return page

    def _games_dir(self):
        return output_dir("games", getattr(self.app, "cfg", {}))

    def _latest_folder(self, base):
        try:
            items = [os.path.join(base, n) for n in os.listdir(base) if os.path.isdir(os.path.join(base, n))]
            items.sort(key=lambda p: os.path.getmtime(p), reverse=True)
            return items[0] if items else ""
        except Exception:
            return ""

    def improve_click(self):
        folder = self.improve_folder.get().strip()
        if not folder:
            folder = self._latest_folder(self._games_dir()) or self._latest_folder(
                output_dir("designs", getattr(self.app, "cfg", {})))
        if not folder:
            self.app.submit_from_panel("Nothing to improve yet. Make a game or art in the Create tab first, then click Improve it.")
            return
        prompt = (
            'Improve the game or design in the folder %s. First look at the files with project_overview and read_file, then make it better in every way that fits its dream. '
            'If it is a game: make levels richer and fairer, improve art, colors and feel, add sounds or particles or polish, export it for PC and phones with export_game, check it with test_project, open it, zip it and share_folder it. '
            'If it is art or a design: restyle it with stronger layout, type and colors, regenerate images with sharper prompts if that helps, then open it and zip it. '
            'Say clearly what you improved and give the share link.'
        ) % folder
        self.app.submit_from_panel(prompt)

    def make_game_click(self):
        kind = self.game_kind.get()
        title = self.game_title.get().strip() or "My Game"
        idea = self.game_idea.get().strip()
        accent = self.game_accent.get().split()[-1]
        folder = os.path.join(self._games_dir(), self._safe_name(title, "MyGame"))
        prompt = (
            'Make a complete, beautiful %s game called "%s" in %s with accent color %s. Use make_game with kind %s, title "%s" and accent %s. '
            'Then make a logo image for the game with create_image and put it inside the game folder, improve or add levels in levels.js so it is fun and looks polished, '
            'open it in the browser, zip_folder it, and share_folder it so I can play on my phone. '
            'If my idea below clearly fits another kind or a custom game, pick the best one instead. '
        ) % (kind.replace("_", " "), title, folder, accent, kind, title, accent)
        if idea:
            prompt += "My idea, exactly as I dream it: %s. Theme the title, colors, levels, art, sounds and rules to match this dream. " % idea
        prompt += "Check that the game works before you finish, then tell me the share link and the zip path."
        self.app.submit_from_panel(prompt)

    def make_art_click(self):
        kind = self.art_kind.get()
        title = self.art_title.get().strip() or "My Design"
        subtitle = self.art_sub.get().strip() or "Made with Clicker"
        accent = self.art_accent.get().split()[-1]
        folder = os.path.join(output_dir("designs", getattr(self.app, "cfg", {})), self._safe_name(title, "MyDesign"))
        prompt = (
            'Make a beautiful %s design called "%s" with subtitle "%s" and accent color %s in %s. '
            'Use make_design with kind %s, title "%s", subtitle "%s", accent %s. Add art with create_image if it makes it look better, '
            'open it in the browser, zip_folder it, and tell me where the files are.'
        ) % (kind, title, subtitle, accent, folder, kind, title, subtitle, accent)
        self.app.submit_from_panel(prompt)

    def _btn(self, parent, text, command):
        return tk.Button(parent, text=text, command=command, bg=PANEL, fg=TEXT,
                         activebackground="#22d3ee", activeforeground="#ffffff", relief="flat",
                         bd=0, font=("Segoe UI", -11), padx=10, pady=5, cursor="hand2",
                         highlightthickness=0)

    def _small_btn(self, parent, text, command):
        button = self._btn(parent, text, command)
        button.config(font=("Segoe UI", -10), padx=7, pady=3)
        return button

    def show_tab(self, name):
        for page in (self.home_page, self.rem_page, self.wf_page, self.agents_page, self.suggestions_page,
                     self.mem_page, self.skills_page, self.create_page, self.stream_page):
            page.pack_forget()
        pages = {"Home": self.home_page, "Reminders": self.rem_page, "Workflows": self.wf_page,
                 "Agents": self.agents_page, "Suggestions": self.suggestions_page,
                 "Memory": self.mem_page, "Skills": self.skills_page, "Create": self.create_page,
                 "Stream": self.stream_page}
        pages.get(name, self.home_page).pack(fill="both", expand=True)
        for key, button in self.tab_buttons.items():
            button.config(bg=BLUE if key == name else PANEL)

    def refresh(self):
        try:
            snap = memory.get_store().snapshot()
        except Exception:
            return
        lines = []
        for item in reversed(snap.get("history", [])[-40:]):
            when = (item.get("time") or "").replace("T", " ")[:16]
            question = item.get("question", "")
            answer = item.get("answer", "")
            lines.append("%s  You: %s" % (when, question))
            if answer:
                lines.append("              Clicker: %s" % answer)
            lines.append("")
        header = []
        phone = getattr(self.app, "phone", None)
        if phone is not None:
            link = getattr(phone, "secure_url", "") or getattr(phone, "url", "")
            if link:
                header = ["Phone (same Wi-Fi): " + link, ""]
        body = "\n".join(header + lines).strip() or "Nothing here yet. Press the hotkey and ask Clicker something."
        self.home_text.config(state="normal")
        self.home_text.delete("1.0", "end")
        self.home_text.insert("1.0", body)
        self.home_text.config(state="disabled")

        self.reminders = [r for r in snap.get("reminders", []) if not r.get("done")]
        self.reminders.sort(key=lambda r: r.get("due", ""))
        self.rem_list.delete(0, "end")
        for r in self.reminders:
            due = (r.get("due") or "").replace("T", " ")[:16]
            kind = "Task" if r.get("kind") == "routine" else "Reminder"
            repeat = r.get("repeat") or "none"
            extra = "" if repeat == "none" else "  (repeats: %s)" % repeat
            if r.get("kind") == "routine" and r.get("runs"):
                last = str(r.get("last_result", "")).replace("\n", " ").strip()[:70]
                extra += "  |  ran %dx" % int(r.get("runs", 0) or 0)
                if last:
                    extra += ": " + last
            self.rem_list.insert("end", "%s  [%s] %s%s" % (due, kind, r.get("text", ""), extra))
        if not self.reminders:
            self.rem_list.insert("end", "No reminders or scheduled tasks yet.")

        self.workflows = workflows.list_workflows()
        running_wid = getattr(self.app, "_workflow_id", "") or ""
        self.wf_list.delete(0, "end")
        for w in self.workflows:
            status = str(w.get("status") or "paused").lower()
            label = workflows.STATUS_LABELS.get(status, status)
            if status == "active":
                label = "running now" if w.get("id") == running_wid else "active - in queue"
            extra = []
            if w.get("repo"):
                extra.append("repo " + str(w.get("repo")))
            if w.get("folder"):
                extra.append("folder " + str(w.get("folder")))
            last = " ".join(str(w.get("last_result") or "").split())[:60]
            line = "\u25cf %s  [%s]  round %d  %s" % (
                w.get("name") or "Workflow", label, int(w.get("round", 0) or 0), "  ".join(extra))
            if last:
                line += "  |  " + last
            self.wf_list.insert("end", line)
        if not self.workflows:
            self.wf_list.insert("end", "No workflows yet. Tap New workflow or ask Clicker to start a workflow.")

        self.facts = list(snap.get("facts", []))
        self.mem_list.delete(0, "end")
        for fact in self.facts:
            self.mem_list.insert("end", fact.get("text", ""))
        if not self.facts:
            self.mem_list.insert("end", "Nothing remembered yet.")

        self.skills = list(snap.get("skills", []))
        self.skills_list.delete(0, "end")
        for skill in self.skills:
            steps = " ".join((skill.get("steps") or "").split())
            self.skills_list.insert("end", "%s  -  %s" % (skill.get("name", ""), steps[:120]))
        if not self.skills:
            self.skills_list.insert("end", "No skills saved yet.")

        try:
            self.agents = agents.list_agents()
        except Exception:
            self.agents = []
        agent_rows = []
        for agent in self.agents:
            role = (" - " + agent.get("role", "")) if agent.get("role") else ""
            mem_count = len(agent.get("memory") or [])
            agent_rows.append("%s [%s]%s  |  memory %d  |  %s" % (
                agent.get("name", "Agent"), agent.get("id", ""), role, mem_count,
                os.path.basename(agent.get("folder", ""))))
        if not agent_rows:
            agent_rows.append("No named agents yet. Click New agent to make one.")
        for box in (self.agents_list, self.home_agents_list):
            box.delete(0, "end")
            for line in agent_rows:
                box.insert("end", line)

        try:
            self.suggestions = [item for item in suggestions.generate(cfg=getattr(self.app, "cfg", {}))
                                if not item.get("accepted")]
        except Exception:
            self.suggestions = []
        suggestion_rows = []
        for item in self.suggestions:
            suggestion_rows.append("%s  [%s]  (%d min)  %s" % (
                item.get("title", "Suggestion"), item.get("id", ""), int(item.get("minutes", 5) or 5),
                item.get("description", "")))
        if not suggestion_rows:
            suggestion_rows.append("No suggestions right now. Click Refresh later.")
        for box in (self.suggestions_list, self.home_suggestions_list):
            box.delete(0, "end")
            for line in suggestion_rows:
                box.insert("end", line)

        try:
            stream_text = streamer.panel_text()
        except Exception:
            stream_text = ""
        self.stream_text.config(state="normal")
        self.stream_text.delete("1.0", "end")
        self.stream_text.insert("1.0", stream_text)
        self.stream_text.config(state="disabled")

    def brief_me(self):
        self.app.submit_from_panel(
            "Give me my daily briefing. Use daily_briefing. If you need my city for weather, ask me once, then remember it.")

    def notes_click(self):
        self.app.submit_from_panel(
            "Show me my notes, meetings and today's schedule. Use schedule action today and notes action missed and list. Give me a short update and tell me what I may have missed.")

    def what_can_you_do(self):
        self.app.submit_from_panel(
            "In simple words, list the main things you can do for me on my PC, phone and smart home. Keep it short and friendly.")

    def smart_home_settings(self):
        top = tk.Toplevel(self.win)
        top.title("Smart home - Home Assistant")
        top.configure(bg=BG)
        top.geometry("500x330")
        tk.Label(top, text="Smart home (Home Assistant)", bg=BG, fg=ACCENT,
                 font=("Segoe UI", -15, "bold")).pack(anchor="w", padx=14, pady=(12, 4))
        state = "Connected." if homekit.configured(getattr(self.app, "cfg", {})) else "Not set up yet."
        tk.Label(top, text="Status: " + state, bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        tk.Label(top, text="Home Assistant URL (for example http://homeassistant.local:8123)", bg=BG, fg="#9fd8ea",
                 font=("Segoe UI", -10)).pack(anchor="w", padx=14, pady=(10, 0))
        url_var = tk.StringVar(value=str((getattr(self.app, "cfg", {}) or {}).get("ha_url", "")))
        tk.Entry(top, textvariable=url_var, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=("Segoe UI", -11)).pack(fill="x", padx=14, pady=(2, 8))
        tk.Label(top, text="Long-lived access token (Home Assistant profile > Security > Long-lived access tokens)", bg=BG,
                 fg="#9fd8ea", font=("Segoe UI", -10), wraplength=470, justify="left").pack(anchor="w", padx=14)
        token_var = tk.StringVar(value=str((getattr(self.app, "cfg", {}) or {}).get("ha_token", "")))
        tk.Entry(top, textvariable=token_var, show="*", bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=("Segoe UI", -11)).pack(fill="x", padx=14, pady=(2, 8))
        tk.Label(top, text="Clicker talks to Home Assistant on your local network or secure remote URL. The token is saved only in Clicker settings.",
                 bg=BG, fg="#7dd3fc", font=("Segoe UI", -9), wraplength=470, justify="left").pack(anchor="w", padx=14, pady=(0, 10))
        row = tk.Frame(top, bg=BG)
        row.pack(fill="x", padx=14, pady=(0, 10))

        def save_home():
            url = url_var.get().strip().rstrip("/")
            token = token_var.get().strip()
            if url and not (url.startswith("http://") or url.startswith("https://")):
                messagebox.showerror("Clicker smart home", "The URL must start with http:// or https://.", parent=top)
                return
            if bool(url) != bool(token):
                messagebox.showerror("Clicker smart home", "Give both the URL and the token, or leave both empty to turn smart home off.", parent=top)
                return
            cfg = dict(getattr(self.app, "cfg", {}) or {})
            cfg["ha_url"] = url
            cfg["ha_token"] = token
            problem = self.app.apply_config(cfg)
            if problem:
                messagebox.showerror("Clicker smart home", problem, parent=top)
                return
            messagebox.showinfo("Clicker smart home", "Smart home settings saved. Ask Clicker: turn on the kitchen light.",
                                parent=getattr(self.app, "root", None))

        self._btn(row, "Save", save_home).pack(side="right", padx=2)
        self._btn(row, "Cancel", top.destroy).pack(side="right", padx=2)

    def run_reminder(self):
        selection = self.rem_list.curselection()
        if not selection or selection[0] >= len(self.reminders):
            return
        item = self.reminders[selection[0]]
        if item.get("kind") != "routine":
            messagebox.showinfo("Clicker task", "That is a reminder, not a scheduled task.", parent=self.win)
            return
        self.app.post(lambda e=dict(item): self.app.start_routine(e))
        messagebox.showinfo("Clicker task", "Clicker is starting that task now.", parent=self.win)

    def new_reminder(self):
        store = memory.get_store()
        top = tk.Toplevel(self.win)
        top.title("New scheduled task")
        top.configure(bg=BG)
        top.geometry("440x430")
        tk.Label(top, text="New scheduled task", bg=BG, fg=ACCENT, font=("Segoe UI", -15, "bold")).pack(anchor="w", padx=14, pady=(12, 6))
        tk.Label(top, text="Task name", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        title_var = tk.StringVar(value="")
        tk.Entry(top, textvariable=title_var, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", -11)).pack(fill="x", padx=14, pady=(2, 8))
        tk.Label(top, text="What should Clicker do?", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        prompt_box = tk.Text(top, height=4, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", wrap="word", font=("Segoe UI", -11))
        prompt_box.pack(fill="x", padx=14, pady=(2, 8))
        prompt_box.insert("1.0", "Check my schedule and reminders, then give me a short plan for today.")
        row_time = tk.Frame(top, bg=BG)
        row_time.pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(row_time, text="Time", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(side="left")
        time_var = tk.StringVar(value="09:00")
        tk.Entry(row_time, textvariable=time_var, width=8, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", -11)).pack(side="left", padx=(6, 14))
        tk.Label(row_time, text="Repeat", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(side="left")
        repeat_var = tk.StringVar(value="daily")
        tk.OptionMenu(row_time, repeat_var, "daily", "weekdays", "weekly", "none").pack(side="left", padx=6)
        tk.Label(top, text="Start date (optional, YYYY-MM-DD)", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        date_var = tk.StringVar(value="")
        tk.Entry(top, textvariable=date_var, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", -11)).pack(fill="x", padx=14, pady=(2, 6))
        tk.Label(top, text="Clicker must be open to run it. A missed task runs when Clicker opens next.", bg=BG, fg="#7dd3fc", font=("Segoe UI", -9), wraplength=400, justify="left").pack(anchor="w", padx=14, pady=(0, 8))
        row_btn = tk.Frame(top, bg=BG)
        row_btn.pack(fill="x", padx=14, pady=(2, 8))

        def save_task():
            title = title_var.get().strip()
            prompt = prompt_box.get("1.0", "end").strip()
            if not title and not prompt:
                messagebox.showerror("Clicker task", "Give the task a name or say what Clicker should do.", parent=top)
                return
            try:
                due = memory.next_scheduled_due(time_var.get(), repeat_var.get(), date_var.get().strip())
            except Exception as exc:
                messagebox.showerror("Clicker task", str(exc), parent=top)
                return
            store.add_reminder(title or prompt[:80], due.isoformat(), repeat_var.get(),
                               kind="routine", prompt=prompt or title)
            top.destroy()
            self.refresh()

        self._btn(row_btn, "Save task", save_task).pack(side="right", padx=2)
        self._btn(row_btn, "Cancel", top.destroy).pack(side="right", padx=2)

    def done_reminder(self):
        selection = self.rem_list.curselection()
        if not selection or selection[0] >= len(self.reminders):
            return
        memory.get_store().complete_reminder(self.reminders[selection[0]]["id"])
        self.refresh()

    def show_reminder_result(self):
        selection = self.rem_list.curselection()
        if not selection or selection[0] >= len(self.reminders):
            return
        item = self.reminders[selection[0]]
        title = item.get("text", "Task")
        result = item.get("last_result") or ""
        if not result:
            messagebox.showinfo("Clicker task", "No result yet for: " + title, parent=self.win)
            return
        when = str(item.get("last_run", "")).replace("T", " ")[:16]
        body = "%s\nRan %dx, last at %s\n\n%s" % (
            title, int(item.get("runs", 0) or 0), when or "unknown time", result[:4000])
        messagebox.showinfo("Clicker task result", body, parent=self.win)

    def delete_reminder(self):
        selection = self.rem_list.curselection()
        if not selection or selection[0] >= len(self.reminders):
            return
        memory.get_store().delete_reminder(self.reminders[selection[0]]["id"])
        self.refresh()

    def _selected_workflow(self):
        selection = self.wf_list.curselection()
        if not selection or selection[0] >= len(self.workflows):
            messagebox.showinfo("Clicker workflow", "Pick a workflow in the list first.", parent=self.win)
            return None
        return self.workflows[selection[0]]

    def new_workflow(self):
        top = tk.Toplevel(self.win)
        top.title("New workflow")
        top.configure(bg=BG)
        top.geometry("480x540")
        tk.Label(top, text="New workflow", bg=BG, fg=ACCENT, font=("Segoe UI", -15, "bold")).pack(anchor="w", padx=14, pady=(12, 4))
        tk.Label(top, text="Several workflows can be active at once. Clicker works them in turns, one round each, from the PC or your phone.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=440, justify="left").pack(anchor="w", padx=14, pady=(0, 8))
        tk.Label(top, text="Name (optional)", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        name_var = tk.StringVar(value="")
        tk.Entry(top, textvariable=name_var, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", -11)).pack(fill="x", padx=14, pady=(2, 8))
        tk.Label(top, text="What should Clicker do?", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        goal_box = tk.Text(top, height=6, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", wrap="word", font=("Segoe UI", -11))
        goal_box.pack(fill="x", padx=14, pady=(2, 8))
        tk.Label(top, text="GitHub repo (optional, owner/name or link)", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        repo_var = tk.StringVar(value="")
        tk.Entry(top, textvariable=repo_var, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", -11)).pack(fill="x", padx=14, pady=(2, 8))
        tk.Label(top, text="Project folder on this PC (optional)", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        folder_var = tk.StringVar(value="")
        tk.Entry(top, textvariable=folder_var, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", -11)).pack(fill="x", padx=14, pady=(2, 8))
        tk.Label(top, text="A workflow that needs a login or a decision stops with a red dot and tells you what it needs. It still follows Clicker's safety rules.",
                 bg=BG, fg="#7dd3fc", font=("Segoe UI", -9), wraplength=440, justify="left").pack(anchor="w", padx=14, pady=(0, 8))
        row_btn = tk.Frame(top, bg=BG)
        row_btn.pack(fill="x", padx=14, pady=(2, 8))

        def save_workflow():
            goal = goal_box.get("1.0", "end").strip()
            if not goal:
                messagebox.showerror("Clicker workflow", "Tell Clicker what the workflow should do.", parent=top)
                return
            try:
                entry = workflows.create(goal, name=name_var.get(), repo=repo_var.get(), folder=folder_var.get())
            except Exception as exc:
                messagebox.showerror("Clicker workflow", str(exc), parent=top)
                return
            top.destroy()
            try:
                self.app.post(lambda w=entry["id"]: self.app.begin_workflow(w))
            except Exception:
                pass
            self.refresh()

        self._btn(row_btn, "Create workflow", save_workflow).pack(side="right", padx=2)
        self._btn(row_btn, "Cancel", top.destroy).pack(side="right", padx=2)

    def run_workflow(self):
        item = self._selected_workflow()
        if not item:
            return
        wid = item.get("id")
        workflows.update(wid, status="active", errors=0)
        try:
            if hasattr(self.app, "begin_workflow"):
                self.app.post(lambda w=wid: self.app.begin_workflow(w))
        except Exception:
            pass
        self.refresh()

    def pause_workflow(self):
        item = self._selected_workflow()
        if not item:
            return
        wid = item.get("id")
        workflows.set_status(wid, "paused", "Paused by the user.")
        try:
            if hasattr(self.app, "pause_workflow"):
                self.app.post(lambda w=wid: self.app.pause_workflow(w))
        except Exception:
            pass
        self.refresh()

    def stop_workflow(self):
        item = self._selected_workflow()
        if not item:
            return
        wid = item.get("id")
        workflows.set_status(wid, "stopped", "Stopped by the user.")
        try:
            if hasattr(self.app, "stop_workflow"):
                self.app.post(lambda w=wid: self.app.stop_workflow(w))
        except Exception:
            pass
        self.refresh()

    def delete_workflow(self):
        item = self._selected_workflow()
        if not item:
            return
        if not messagebox.askyesno("Clicker workflow", "Delete workflow \"%s\"?" % item.get("name", "Workflow"), parent=self.win):
            return
        wid = item.get("id")
        workflows.delete(wid)
        try:
            if hasattr(self.app, "delete_workflow"):
                self.app.post(lambda w=wid: self.app.delete_workflow(w))
        except Exception:
            pass
        self.refresh()

    def show_workflow_result(self):
        item = self._selected_workflow()
        if not item:
            return
        status = workflows.STATUS_LABELS.get(item.get("status"), item.get("status"))
        body = ("%s\nStatus: %s\nRound: %d\nRepo: %s\nFolder: %s\n\nGoal: %s\n\nLast result: %s"
                % (item.get("name", "Workflow"), status, int(item.get("round", 0) or 0),
                   item.get("repo") or "none", item.get("folder") or "none", item.get("goal", ""),
                   item.get("last_result") or "No result yet."))
        messagebox.showinfo("Clicker workflow", body[:4000], parent=self.win)

    def forget_fact(self):
        selection = self.mem_list.curselection()
        if not selection or selection[0] >= len(self.facts):
            return
        memory.get_store().forget_fact_at(selection[0])
        self.refresh()

    def delete_skill(self):
        selection = self.skills_list.curselection()
        if not selection or selection[0] >= len(self.skills):
            return
        memory.get_store().delete_skill(self.skills[selection[0]].get("name", ""))
        self.refresh()

    # --- named agents (HeyClicky Clickys style) ---
    def _selected_agent(self, listbox=None):
        box = listbox or self.agents_list
        selection = box.curselection()
        if not selection or selection[0] >= len(self.agents):
            messagebox.showinfo("Clicker agent", "Pick an agent in the list first.", parent=self.win)
            return None
        return self.agents[selection[0]]

    def new_agent_click(self):
        top = tk.Toplevel(self.win)
        top.title("New named agent")
        top.configure(bg=BG)
        top.geometry("500x440")
        tk.Label(top, text="New named agent", bg=BG, fg=ACCENT, font=("Segoe UI", -15, "bold")).pack(anchor="w", padx=14, pady=(12, 4))
        tk.Label(top, text="Each agent keeps its own instructions, memory, chat history and folder. Ask it from this panel.",
                 bg=BG, fg="#9fd8ea", font=("Segoe UI", -10), wraplength=460, justify="left").pack(anchor="w", padx=14, pady=(0, 8))
        tk.Label(top, text="Name", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        name_var = tk.StringVar(value="")
        tk.Entry(top, textvariable=name_var, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", -11)).pack(fill="x", padx=14, pady=(2, 8))
        tk.Label(top, text="Role (optional, like writer, coder, planner)", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        role_var = tk.StringVar(value="")
        tk.Entry(top, textvariable=role_var, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", -11)).pack(fill="x", padx=14, pady=(2, 8))
        tk.Label(top, text="Instructions", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        inst_box = tk.Text(top, height=6, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", wrap="word", font=("Segoe UI", -11))
        inst_box.pack(fill="x", padx=14, pady=(2, 8))
        inst_box.insert("1.0", "Be helpful, clear and honest. Use my preferences and memory.")
        row = tk.Frame(top, bg=BG)
        row.pack(fill="x", padx=14, pady=(2, 8))

        def save_agent():
            try:
                agents.create_agent(name_var.get(), inst_box.get("1.0", "end").strip(), role_var.get(), cfg=getattr(self.app, "cfg", {}))
            except Exception as exc:
                messagebox.showerror("Clicker agent", str(exc), parent=top)
                return
            top.destroy()
            self.refresh()

        self._btn(row, "Create agent", save_agent).pack(side="right", padx=2)
        self._btn(row, "Cancel", top.destroy).pack(side="right", padx=2)

    def ask_agent_click(self, item=None):
        item = item or self._selected_agent()
        if not item:
            return
        top = tk.Toplevel(self.win)
        top.title("Ask " + item.get("name", "agent"))
        top.configure(bg=BG)
        top.geometry("480x300")
        tk.Label(top, text="Talk to " + item.get("name", "agent"), bg=BG, fg=ACCENT, font=("Segoe UI", -15, "bold")).pack(anchor="w", padx=14, pady=(12, 4))
        tk.Label(top, text="Your message", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        box = tk.Text(top, height=5, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", wrap="word", font=("Segoe UI", -11))
        box.pack(fill="x", padx=14, pady=(2, 8))
        box.insert("1.0", "Say hello and tell me what you can help with.")
        row = tk.Frame(top, bg=BG)
        row.pack(fill="x", padx=14, pady=(2, 8))

        def send():
            question = box.get("1.0", "end").strip()
            if not question:
                messagebox.showerror("Clicker agent", "Type a message first.", parent=top)
                return
            name = item.get("name", "")
            prompt = (
                "Talk to my named agent %s. Use agents action get with name %s and action recall to load its instructions and memory. "
                "Follow its role and instructions. Answer my message below in its voice. Then save our turn with agents action log "
                "(name %s, question and answer).\n\nMy message: %s"
            ) % (name, name, name, question)
            top.destroy()
            self.app.submit_from_panel(prompt)

        self._btn(row, "Send", send).pack(side="right", padx=2)
        self._btn(row, "Cancel", top.destroy).pack(side="right", padx=2)

    def remember_agent_click(self, item=None):
        item = item or self._selected_agent()
        if not item:
            return
        top = tk.Toplevel(self.win)
        top.title("Remember for " + item.get("name", "agent"))
        top.configure(bg=BG)
        top.geometry("460x210")
        tk.Label(top, text="Save a fact for " + item.get("name", "agent"), bg=BG, fg=ACCENT, font=("Segoe UI", -14, "bold")).pack(anchor="w", padx=14, pady=(12, 4))
        fact_var = tk.StringVar(value="")
        tk.Entry(top, textvariable=fact_var, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", -11)).pack(fill="x", padx=14, pady=(4, 10))
        row = tk.Frame(top, bg=BG)
        row.pack(fill="x", padx=14, pady=(2, 8))

        def save_fact():
            try:
                agents.remember(item.get("name", ""), fact_var.get())
            except Exception as exc:
                messagebox.showerror("Clicker agent", str(exc), parent=top)
                return
            top.destroy()
            self.refresh()

        self._btn(row, "Save memory", save_fact).pack(side="right", padx=2)
        self._btn(row, "Cancel", top.destroy).pack(side="right", padx=2)

    def show_agent_click(self):
        item = self._selected_agent()
        if not item:
            return
        full = agents.get_agent(item.get("name", "")) or item
        body = agents.describe_agent(full, full=True)
        top = tk.Toplevel(self.win)
        top.title("Agent " + full.get("name", ""))
        top.configure(bg=BG)
        top.geometry("560x430")
        tk.Label(top, text=full.get("name", "Agent"), bg=BG, fg=ACCENT, font=("Segoe UI", -16, "bold")).pack(anchor="w", padx=14, pady=(12, 4))
        text = tk.Text(top, bg=PANEL, fg=TEXT, relief="flat", wrap="word", font=("Segoe UI", -11), padx=10, pady=8)
        text.pack(fill="both", expand=True, padx=14, pady=(4, 8))
        text.insert("1.0", body)
        text.config(state="disabled")
        self._btn(top, "Close", top.destroy).pack(anchor="e", padx=14, pady=(0, 10))

    def open_agent_folder(self):
        item = self._selected_agent()
        if not item:
            return
        folder = item.get("folder", "")
        if not folder or not os.path.isdir(folder):
            messagebox.showinfo("Clicker agent", "That agent folder does not exist yet.", parent=self.win)
            return
        try:
            os.startfile(folder)
        except Exception as exc:
            messagebox.showerror("Clicker agent", str(exc), parent=self.win)

    def delete_agent_click(self):
        item = self._selected_agent()
        if not item:
            return
        if not messagebox.askyesno("Clicker agent", "Delete agent \"%s\"? Its files stay in the folder." % item.get("name", "Agent"), parent=self.win):
            return
        agents.delete_agent(item.get("name", ""))
        self.refresh()

    # --- proactive suggestions (HeyClicky style) ---
    def _selected_suggestion(self, listbox=None):
        box = listbox or self.suggestions_list
        selection = box.curselection()
        if not selection or selection[0] >= len(self.suggestions):
            messagebox.showinfo("Clicker suggestions", "Pick a suggestion in the list first.", parent=self.win)
            return None
        return self.suggestions[selection[0]]

    def do_suggestion(self, item=None):
        item = item or self._selected_suggestion()
        if not item:
            return
        suggestions.accept(item.get("id", ""), cfg=getattr(self.app, "cfg", {}))
        prompt = item.get("prompt") or item.get("title", "")
        self.refresh()
        self.app.post(lambda p=prompt: self.app.start_task(p, prompt_bar=False))

    def adjust_suggestion(self, item=None):
        item = item or self._selected_suggestion()
        if not item:
            return
        top = tk.Toplevel(self.win)
        top.title("Adjust suggestion")
        top.configure(bg=BG)
        top.geometry("460x220")
        tk.Label(top, text="Adjust: " + item.get("title", "Suggestion"), bg=BG, fg=ACCENT, font=("Segoe UI", -14, "bold"), wraplength=420, justify="left").pack(anchor="w", padx=14, pady=(12, 4))
        tk.Label(top, text="What should change?", bg=BG, fg="#9fd8ea", font=("Segoe UI", -10)).pack(anchor="w", padx=14)
        change_var = tk.StringVar(value="")
        tk.Entry(top, textvariable=change_var, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", -11)).pack(fill="x", padx=14, pady=(2, 10))
        row = tk.Frame(top, bg=BG)
        row.pack(fill="x", padx=14, pady=(2, 8))

        def save_change():
            change = change_var.get().strip()
            if not change:
                messagebox.showerror("Clicker suggestions", "Type what should change first.", parent=top)
                return
            suggestions.adjust(item.get("id", ""), change)
            top.destroy()
            self.refresh()

        self._btn(row, "Save change", save_change).pack(side="right", padx=2)
        self._btn(row, "Cancel", top.destroy).pack(side="right", padx=2)

    def dismiss_suggestion(self, item=None):
        item = item or self._selected_suggestion()
        if not item:
            return
        suggestions.dismiss(item.get("id", ""))
        self.refresh()

    def reset_suggestions(self):
        suggestions.execute_suggestions({"action": "reset"})
        self.refresh()

    def lift(self):
        try:
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
        except Exception:
            pass

    def close(self):
        self.app.panel_win = None
        try:
            self.win.destroy()
        except Exception:
            pass
