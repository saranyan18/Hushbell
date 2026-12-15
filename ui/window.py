"""Main window: a small status orb + typed input. Conversations are voice-only (never shown).
Task results (e.g. weather) open in a separate dashboard window."""
import math
import time
import tkinter as tk
import traceback

import config
from ui.panels import PANELS
from ui.state import state

BG, PANEL, TEXT, MUTED = "#0f1115", "#171a21", "#e5e7eb", "#9ca3af"
COLORS = {"loading": "#6b7280", "listening": "#22c55e", "transcribing": "#eab308",
          "thinking": "#a855f7", "searching": "#3b82f6", "speaking": "#f97316", "error": "#ef4444"}
LABELS = {"loading": "Starting up", "listening": "Listening", "transcribing": "Transcribing",
          "thinking": "Thinking", "searching": "Working on it", "speaking": "Speaking", "error": "Error"}
SPINNING = {"loading", "transcribing", "thinking", "searching"}
MIC_FULL = 0.1   # mic RMS that fills the meter
OUT_FULL = 0.15  # speaker RMS that makes the orb fully expand


def blend(c1: str, c2: str, t: float) -> str:
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Butler")
        root.configure(bg=BG)
        root.geometry("420x520")
        root.minsize(360, 460)

        # typed input (packed first so it stays at the bottom)
        bar = tk.Frame(root, bg=BG)
        bar.pack(side="bottom", fill="x", padx=18, pady=(8, 16))
        tk.Label(bar, text="Or type a request and press Enter", font=("Segoe UI", 9),
                 bg=BG, fg=MUTED).pack(anchor="w", pady=(0, 4))
        self.entry = tk.Entry(bar, font=("Segoe UI", 12), bg=PANEL, fg=TEXT, insertbackground=TEXT,
                              relief="flat")
        self.entry.pack(fill="x", ipady=8)
        self.entry.bind("<Return>", self.on_submit)

        self.orb = tk.Canvas(root, height=240, bg=BG, highlightthickness=0)
        self.orb.pack(fill="x")
        self.status_lbl = tk.Label(root, font=("Segoe UI", 18, "bold"), bg=BG, fg=TEXT)
        self.status_lbl.pack()
        self.detail_lbl = tk.Label(root, font=("Segoe UI", 10), bg=BG, fg=MUTED, wraplength=380)
        self.detail_lbl.pack(pady=(0, 8))

        self.meter = None
        if config.SHOW_MIC_METER:
            self.meter = tk.Canvas(root, width=360, height=40, bg=BG, highlightthickness=0)
            self.meter.pack()

        self.dash = None
        self.panel_seen = 0
        self.level = 0.0
        self.speaking_until = 0.0
        self.shown = None
        self.t0 = time.time()
        self.tick()

    # ---------------------------------------------------------------- loop
    def tick(self):
        if state.should_quit:
            self.root.destroy()
            return
        try:
            self.update()
        except Exception:
            traceback.print_exc()
        self.root.after(33, self.tick)

    def update(self):
        now = time.time()
        t = now - self.t0
        status, detail = state.snapshot()

        # while audio is actually playing, show "speaking" (short hold bridges the gaps)
        if state.out_level > 0.01:
            self.speaking_until = now + 0.4
        speaking = now < self.speaking_until
        eff = "speaking" if speaking else status
        color = COLORS.get(eff, "#6b7280")

        if speaking:
            target = min(1.0, state.out_level / OUT_FULL)
        elif eff == "listening":
            target = min(1.0, state.mic_level / (MIC_FULL * 0.6))
        else:
            target = 0.0
        self.level += (target - self.level) * 0.35

        self.draw_orb(eff, color, t)
        if self.meter is not None:
            self.draw_meter()

        key = (eff, "" if speaking else detail)
        if key != self.shown:
            self.shown = key
            self.status_lbl.config(text=LABELS.get(eff, eff), fg=color)
            self.detail_lbl.config(text=key[1])

        ver, panel = state.panel_snapshot()
        if ver != self.panel_seen:
            self.panel_seen = ver
            if panel:
                self.open_panel(*panel)

    # ---------------------------------------------------------------- drawing
    def draw_orb(self, status, color, t):
        c = self.orb
        c.delete("all")
        w = max(c.winfo_width(), 100)
        cx, cy = w / 2, 120
        r = 38 + 4 * (0.5 + 0.5 * math.sin(t * 2.2)) + 30 * self.level
        for scale, alpha in ((1.5, 0.10), (1.28, 0.20), (1.1, 0.38)):
            rr = r * scale
            c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill=blend(BG, color, alpha), outline="")
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="")
        if status in SPINNING:
            rr = r * 1.22
            for off in (0, 180):
                c.create_arc(cx - rr, cy - rr, cx + rr, cy + rr, start=(t * 240 + off) % 360,
                             extent=90, style="arc", outline=TEXT, width=4)

    def draw_meter(self):
        m = self.meter
        m.delete("all")
        w = 360
        lvl = min(1.0, state.mic_level / MIC_FULL)
        hot = state.mic_level > config.MIC_THRESHOLD
        m.create_rectangle(0, 8, w, 18, fill=PANEL, outline="")
        m.create_rectangle(0, 8, w * lvl, 18, fill="#22c55e" if hot else "#4b5563", outline="")
        tx = w * min(1.0, config.MIC_THRESHOLD / MIC_FULL)
        m.create_line(tx, 3, tx, 23, fill="#ef4444", width=2)
        m.create_text(w / 2, 31, text="mic level  (red line = trigger threshold)",
                      fill=MUTED, font=("Segoe UI", 8))

    # ---------------------------------------------------------------- input / dashboards
    def on_submit(self, _event=None):
        text = self.entry.get().strip()
        if text:
            state.submit(text)
            self.entry.delete(0, "end")

    def open_panel(self, kind, data):
        render = PANELS.get(kind)
        if render is None:
            return
        if self.dash is None or not self.dash.winfo_exists():
            self.dash = tk.Toplevel(self.root)
            self.dash.configure(bg=BG)
            self.dash.geometry("720x800")
        for w in self.dash.winfo_children():
            w.destroy()
        render(self.dash, data)
        self.dash.deiconify()
        self.dash.lift()
        self.dash.focus_force()


def run(start_worker):
    """Open the window, start the worker shortly after, and block until it is closed."""
    root = tk.Tk()
    App(root)

    def close():
        state.should_quit = True
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    root.after(300, start_worker)
    root.mainloop()
