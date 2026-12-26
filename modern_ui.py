"""Dashboard design for AssistantUI. Assistant logic stays in ui.py."""
import math
import sys
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk
except ImportError:
    Image = None

PALETTE = dict(BG="#191a36", SIDE="#201f47", CARD="#201f47", CARD2="#161731",
               CYAN="#1fb6c9", BLUE="#15899c", WHITE="#f2f3fa", MUTED="#9396bd",
               BORDER="#2d2d5c")
BG, SIDE, CARD, CARD2, CYAN, BLUE, WHITE, MUTED, BORDER = PALETTE.values()
FONT, BOLD = "Segoe UI", "Segoe UI Semibold"
TOPICS = (("Weather", ("weather", "temperature")), ("YouTube", ("youtube", "video", "song", "play")),
          ("Browser", ("search", "google", "chrome", "tab", "website")), ("Social", ("instagram", "facebook", "whatsapp")),
          ("Apps", ("open", "close", "notepad")), ("Files", ("file", "folder")),
          ("System", ("volume", "screenshot", "lock", "sleep", "restart", "shut")), ("Chat", ()))


def topic_of(text):
    words = text.casefold()
    for name, keys in TOPICS:
        if any(k in words for k in keys):
            return name
    return "Chat"


def label(parent, text, size=10, color=WHITE, bold=False, **kw):
    return tk.Label(parent, text=text, fg=color, bg=parent["bg"], font=(BOLD if bold else FONT, size), **kw)


def _style(self):
    s = ttk.Style()
    s.theme_use("clam")
    s.configure("Treeview", background=CARD2, fieldbackground=CARD2, foreground=WHITE, rowheight=34,
                borderwidth=0, font=(FONT, 10))
    s.configure("Treeview.Heading", background=BORDER, foreground=CYAN, relief="flat", padding=8, font=(BOLD, 9))
    s.map("Treeview", background=[("selected", BLUE)])


_images = {}


def rounded(w, h, r, fill, outside, outline=None):
    """Anti-aliased rounded rectangle, cached as a Tk image."""
    key = (w, h, r, fill, outside, outline)
    if key not in _images:
        img = Image.new("RGB", (w * 4, h * 4), outside)
        ImageDraw.Draw(img).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), r * 4, fill=fill,
                                              outline=outline, width=4)
        _images[key] = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))
    return _images[key]


def round_corners(frame, r=14):
    if not Image:
        return
    outside = frame.master["bg"]
    full = Image.new("RGB", (r * 8, r * 8), outside)
    ImageDraw.Draw(full).ellipse((0, 0, r * 8 - 1, r * 8 - 1), fill=frame["bg"])
    full = full.resize((r * 2, r * 2), Image.LANCZOS)
    for x, y, anchor in ((0, 0, "nw"), (1, 0, "ne"), (0, 1, "sw"), (1, 1, "se")):
        photo = ImageTk.PhotoImage(full.crop((x * r, y * r, x * r + r, y * r + r)))
        corner = tk.Label(frame, image=photo, bd=0, padx=0, pady=0)
        corner.image = photo
        corner.place(relx=x, rely=y, anchor=anchor, bordermode="outside")


def button(self, parent, text, callback, primary=False, width=None):
    base, over = (BLUE, "#1aa8bd") if primary else ("#2b2b5c", "#393975")
    outside = parent["bg"]
    b = tk.Button(parent, text=text, command=callback, fg=WHITE, activeforeground=WHITE,
                  bg=outside, activebackground=outside, relief="flat", bd=0,
                  highlightthickness=0, font=(BOLD, 10), cursor="hand2")
    if not Image:
        b.config(bg=base, activebackground=over, padx=14, pady=6)
        return b
    width = width or tkfont.Font(font=(BOLD, 10)).measure(text) + 36
    normal = rounded(width, 36, 12, base, outside)
    hover = rounded(width, 36, 12, over, outside)
    b.config(image=normal, compound="center")
    b.bind("<Enter>", lambda _e: b.config(image=hover))
    b.bind("<Leave>", lambda _e: b.config(image=normal))
    return b


def _entry(self, parent, hint=""):
    e = tk.Entry(parent, font=(FONT, 11), bg=CARD2, fg=MUTED if hint else WHITE, insertbackground=WHITE,
                 relief="flat", highlightthickness=1, highlightbackground=BORDER, highlightcolor=CYAN)
    if hint:
        e.insert(0, hint)

        def focus(_event):
            if e.get() == hint:
                e.delete(0, "end")
            e.config(fg=WHITE)
        e.bind("<FocusIn>", focus)
    return e


def card(self, parent, title, subtitle=""):
    f = tk.Frame(parent, bg=CARD)
    f.after_idle(lambda: f.winfo_exists() and round_corners(f))
    label(f, title, 12, CYAN, True).pack(anchor="w", padx=17, pady=(12, 2))
    if subtitle:
        label(f, subtitle, 9, MUTED, wraplength=800, justify="left").pack(anchor="w", padx=17)
    return f


def _layout(self):
    # Same pixel sizes as the design, drawn at the screen's real resolution.
    self.root.tk.call("tk", "scaling", 96 / 72)
    try:
        self.root.state("zoomed")
    except tk.TclError:
        pass
    header = tk.Frame(self.root, bg=BG)
    header.pack(fill="x", padx=30, pady=14)
    label(header, "NEXUS", 18, CYAN, True).pack(side="left", padx=(0, 10))
    self.clock = label(header, "", 9, MUTED)
    self.clock.pack(side="right")
    self.side_status = label(header, "", 9, MUTED, justify="left")
    self.side_status.pack(side="right", padx=18)
    self.search_entry = self._entry(header, "Search or enter a command")
    self.search_entry.pack(side="left", fill="x", expand=True, padx=12, ipady=6)
    self.search_entry.bind("<Return>", lambda _e: self._global_search())
    tk.Frame(self.root, bg=BORDER, height=1).pack(fill="x")

    dock = tk.Frame(self.root, bg=SIDE)
    dock.pack(side="bottom", pady=(0, 12))
    dock.after_idle(lambda: round_corners(dock))
    self.nav = {}
    for name in self.PAGES:
        b = tk.Button(dock, text=name, command=lambda n=name: self.show_page(n), font=(FONT, 10), bg=SIDE,
                      fg=WHITE, activebackground=BORDER, activeforeground=CYAN, relief="flat", bd=0,
                      highlightthickness=0, padx=13, pady=10, cursor="hand2")
        b.pack(side="left", padx=2)
        self.nav[name] = b
    self.page_title = label(self.root, "", 16, WHITE, True)
    self.page_title.pack(anchor="w", padx=30, pady=(6, 0))
    self.body = tk.Frame(self.root, bg=BG)
    self.body.pack(fill="both", expand=True, padx=30, pady=(4, 10))
    self._clock()


_frames = {}


def _base():
    img = Image.new("RGB", (1000, 560), BG)
    d = ImageDraw.Draw(img)
    for i in range(130):
        t = (1 - i / 129) ** 4
        color = tuple(int(a + (b - a) * t) for a, b in zip((13, 15, 36), (31, 165, 190)))
        r = 262 - i * 2
        d.ellipse((500 - r, 280 - r, 500 + r, 280 + r), fill=color)
    rim = Image.new("RGB", img.size)
    ImageDraw.Draw(rim).ellipse((238, 18, 762, 542), outline=(30, 190, 220), width=8)
    glow = rim.filter(ImageFilter.GaussianBlur(14))
    sharp = rim.filter(ImageFilter.GaussianBlur(2))
    return ImageChops.add(ImageChops.add(img, glow), sharp)


def _frame(step, busy):
    key = (step, busy)
    if key not in _frames:
        if "base" not in _frames:
            _frames["base"] = _base()
        img = _frames["base"].copy()
        d = ImageDraw.Draw(img)
        phase = step / 48 * math.tau
        loud = 90 if busy else 48
        colors = ((60, 170, 215), (150, 95, 195), (45, 205, 220), (115, 80, 170))
        for k, color in enumerate(colors):
            for j in range(8):
                for x in range(20, 981, 5):
                    u = (x - 500) / 480
                    fade = math.cos(u * math.pi / 2) ** 1.3
                    y = math.sin(u * (7 + k * 2) + phase * (1 if k % 2 else -1) + k + j * 0.13)
                    y = 280 + (y * loud * (1 - j * 0.07) + (j - 4) * 4) * fade
                    d.ellipse((x, y, x + 2, y + 2), fill=color)
        _frames[key] = ImageTk.PhotoImage(img.resize((500, 280), Image.LANCZOS))
    return _frames[key]


def _orb(self, canvas, tick=0):
    if not canvas.winfo_exists():
        return
    canvas.delete("all")
    cx = max(canvas.winfo_width(), 500) / 2
    if Image:
        canvas.create_image(cx, 140, image=_frame(tick % 48, self.busy))
    else:
        canvas.create_oval(cx - 130, 10, cx + 130, 270, outline=CYAN, width=3)
        canvas.create_text(cx, 140, text="pip install pillow", fill=MUTED)
    if tick % 30 == 29:
        self.refresh_home()
    self.root.after(80, lambda: self._orb(canvas, tick + 1))


def mic_icon(parent, command):
    c = tk.Canvas(parent, width=44, height=50, bg=BG, highlightthickness=0, cursor="hand2")
    c.create_line(22, 10, 22, 24, fill=CYAN, width=14, capstyle="round")
    c.create_arc(9, 10, 35, 37, start=180, extent=180, style="arc", outline=CYAN, width=3)
    c.create_line(22, 37, 22, 46, fill=CYAN, width=3, capstyle="round")
    c.bind("<Button-1>", lambda _e: command())
    return c


def home(self):
    self.page_title.config(text="")
    self.body.update_idletasks()
    left = tk.Frame(self.body, bg=BG, width=270)
    right = tk.Frame(self.body, bg=BG, width=300)
    mid = tk.Frame(self.body, bg=BG)
    left.pack(side="left", fill="y")
    right.pack(side="right", fill="y")
    for side in (left, right):
        side.pack_propagate(False)
    mid.pack(side="left", fill="both", expand=True, padx=14)

    label(left, "Previous Search History", 14, WHITE, True).pack(anchor="w", pady=(0, 8))
    self.activity = tk.Frame(left, bg=BG)
    self.activity.pack(fill="x")
    self.button(left, "View all history", lambda: self.show_page("History")).pack(pady=8)

    canvas = tk.Canvas(mid, height=280, bg=BG, highlightthickness=0)
    canvas.pack(fill="x")
    self.transcript = label(mid, "Say or type a command", 12, CYAN, wraplength=520)
    self.transcript.pack(pady=(4, 0))
    self.status = tk.Label(mid, text="IDLE · ASSISTANT READY", font=("Segoe UI Light", 20), fg=WHITE, bg=BG)
    self.status.pack(pady=4)
    controls = tk.Frame(mid, bg=BG)
    controls.pack()
    self.button(controls, "Mute", self.toggle_mute).pack(side="left", padx=6)
    mic_icon(controls, self.listen).pack(side="left", padx=18)
    self.button(controls, "Stop", self.stop).pack(side="left", padx=6)
    row = tk.Frame(mid, bg=BG)
    row.pack(fill="x", pady=12, padx=20)
    self.command_entry = self._entry(row, "Type a command for your assistant…")
    self.command_entry.pack(side="left", fill="x", expand=True, ipady=7)
    self.command_entry.bind("<Return>", lambda _e: self.send())
    self.button(row, "Send", self.send, True).pack(side="left", padx=(8, 0), ipady=2)

    self.system_card = right
    self._seen = None
    self.refresh_home()
    self._orb(canvas)


def refresh_home(self):
    if not hasattr(self, "activity") or not self.activity.winfo_exists():
        return
    backend = sys.modules[type(self).__module__].backend
    turns = backend.recent_chat_history(60)
    asked = [t["text"] for t in turns if t["role"] == "user"]
    replies = [t["text"] for t in turns if t["role"] != "user"]
    state = (len(turns), asked[-1:], replies[-1:])
    if state == self._seen:
        return
    self._seen = state
    for widget in self.activity.winfo_children() + self.system_card.winfo_children():
        widget.destroy()

    kinds = [topic_of(t) for t in asked]
    for i, (name, _keys) in enumerate(TOPICS):
        share = kinds.count(name) / max(len(kinds), 1)
        box = tk.Canvas(self.activity, width=128, height=86, bg=BG, highlightthickness=0, cursor="hand2")
        box.grid(row=i // 2, column=i % 2, padx=(0, 8), pady=(0, 8))
        if Image:
            box.create_image(0, 0, anchor="nw", image=rounded(128, 86, 16, CARD, BG, BORDER))
        else:
            box.config(bg=CARD)
        box.create_text(14, 18, text=name.upper(), anchor="w", fill=CYAN, font=(BOLD, 9))
        box.create_text(14, 52, text=f"{share:.0%}", anchor="w", fill=WHITE, font=(FONT, 9))
        box.create_line(16, 68, 112, 68, fill="#414168", width=6, capstyle="round")
        box.create_line(16, 68, 16 + 96 * share, 68, fill=CYAN, width=6, capstyle="round")
        box.bind("<Button-1>", lambda _e: self.show_page("History"))

    panel = self.system_card
    query = asked[-1] if asked else ""

    def group(title):
        box = tk.Frame(panel, bg=CARD)
        box.pack(fill="x", pady=(0, 10))
        label(box, title, 11, CYAN, True).pack(anchor="w", padx=14, pady=(10, 2))
        box.after_idle(lambda: box.winfo_exists() and round_corners(box))
        return box

    label(panel, "Searched By Command", 14, WHITE, True).pack(anchor="w", pady=(0, 8))
    info_box = group(query[:30].capitalize() if query else "No command yet")
    label(info_box, topic_of(query) if query else "-", 9, MUTED).pack(anchor="w", padx=14)
    label(info_box, (replies[-1][:90] if replies else "Replies appear here."), 10, wraplength=262,
          justify="left").pack(anchor="w", padx=14, pady=(6, 12))

    def act(box, text, command):
        b = self.button(box, text, lambda: self.run_command(command), width=272)
        b.config(state="normal" if query else "disabled")
        b.pack(padx=14, pady=3)

    videos = group("Videos")
    act(videos, "▶   Reviews on YouTube", f"search YouTube for {query} review")
    act(videos, "▶   Unboxing on YouTube", f"search YouTube for {query} unboxing")
    tk.Frame(videos, bg=CARD, height=8).pack()
    stores = group("Nearest Stores")
    act(stores, "Find stores nearby", f"search Google for {query} stores near me")
    tk.Frame(stores, bg=CARD, height=8).pack()
    try:
        info = backend.system_controls.get_system_info()
        line = f"{info.get('system')} {info.get('release')}"
        try:
            import psutil
            line += f"   CPU {psutil.cpu_percent():.0f}%   RAM {psutil.virtual_memory().percent:.0f}%"
        except ImportError:
            pass
        label(panel, line, 9, MUTED).pack(anchor="w", pady=(12, 0))
    except Exception as ex:
        label(panel, f"System data unavailable: {ex}", 9, MUTED, wraplength=290).pack(anchor="w")


def _continue_history(self, tree):
    selected = tree.selection()
    if selected:
        turn = tree.item(selected[0], "values")
        if turn:
            self.show_page("Home")
            self.command_entry.delete(0, "end")
            self.command_entry.config(fg=WHITE)
            self.command_entry.insert(0, f"Continue: {turn[1]}")


def apply(cls):
    """Swap in the new look. Call once, before creating the window."""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    sys.modules[cls.__module__].__dict__.update(PALETTE)
    for fn in (_style, _layout, _entry, card, button, home, refresh_home, _orb, _continue_history):
        setattr(cls, fn.__name__, fn)