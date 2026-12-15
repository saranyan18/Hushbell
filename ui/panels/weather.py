"""Weather dashboard: current conditions, details, next 12 hours, 5-day forecast."""
import tkinter as tk

from ui.panels import panel

BG, CARD, TEXT, MUTED, ACCENT, RAIN = "#0f1115", "#171a21", "#e5e7eb", "#9ca3af", "#f59e0b", "#60a5fa"
EMOJI = "Segoe UI Emoji"


def _hourly_chart(parent, hours):
    W, H = 684, 178
    c = tk.Canvas(parent, width=W, height=H, bg=CARD, highlightthickness=0)
    n = len(hours)
    if n < 2:
        return c
    temps = [h["temp"] for h in hours]
    lo, hi = min(temps), max(temps)
    span = max(hi - lo, 1)
    step = W / n
    pts = []
    for i, h in enumerate(hours):
        x = step * i + step / 2
        y = 56 + (hi - h["temp"]) / span * 44
        pts.append((x, y))
        c.create_text(x, 14, text=h["emoji"], font=(EMOJI, 13), fill=TEXT)
        c.create_text(x, y - 12, text=f"{h['temp']}°", font=("Segoe UI", 9, "bold"), fill=TEXT)
    c.create_line(*[v for p in pts for v in p], fill=ACCENT, width=2, smooth=True)
    for x, y in pts:
        c.create_oval(x - 3, y - 3, x + 3, y + 3, fill=ACCENT, outline="")
    for i, h in enumerate(hours):
        x = step * i + step / 2
        bh = h["pop"] / 100 * 26
        c.create_rectangle(x - 9, 140 - bh, x + 9, 140, fill=RAIN, outline="")
        c.create_text(x, 150, text=f"{h['pop']}%", font=("Segoe UI", 7), fill=RAIN)
        c.create_text(x, 166, text=h["label"], font=("Segoe UI", 8), fill=MUTED)
    return c


@panel("weather")
def render(win, d):
    win.title(f"Weather · {d['place']}")
    u, cur = d["units"], d["current"]
    root = tk.Frame(win, bg=BG, padx=18, pady=16)
    root.pack(fill="both", expand=True)

    tk.Label(root, text=d["place"], font=("Segoe UI", 20, "bold"), bg=BG, fg=TEXT).pack(anchor="w")
    tk.Label(root, text=f"Updated {d['updated']}", font=("Segoe UI", 9), bg=BG, fg=MUTED).pack(anchor="w", pady=(0, 10))

    top = tk.Frame(root, bg=CARD, padx=18, pady=14)
    top.pack(fill="x")
    tk.Label(top, text=cur["emoji"], font=(EMOJI, 54), bg=CARD, fg=TEXT).pack(side="left")
    mid = tk.Frame(top, bg=CARD)
    mid.pack(side="left", padx=16)
    tk.Label(mid, text=f"{cur['temp']}{u['t']}", font=("Segoe UI", 44, "bold"), bg=CARD, fg=TEXT).pack(anchor="w")
    tk.Label(mid, text=f"{cur['desc']}  ·  feels like {cur['feels']}{u['t']}",
             font=("Segoe UI", 11), bg=CARD, fg=MUTED).pack(anchor="w")

    tiles = tk.Frame(root, bg=BG)
    tiles.pack(fill="x", pady=8)
    items = [("Humidity", f"{cur['humidity']}%"), ("Wind", f"{cur['wind']} {u['w']}"),
             ("Pressure", f"{cur['pressure']} hPa"), ("UV index", d["uv"]),
             ("Sunrise", d["sunrise"]), ("Sunset", d["sunset"])]
    for col in range(3):
        tiles.grid_columnconfigure(col, weight=1, uniform="t")
    for i, (k, v) in enumerate(items):
        cell = tk.Frame(tiles, bg=CARD, padx=12, pady=8)
        cell.grid(row=i // 3, column=i % 3, sticky="nsew", padx=4, pady=4)
        tk.Label(cell, text=k, font=("Segoe UI", 9), bg=CARD, fg=MUTED).pack(anchor="w")
        tk.Label(cell, text=str(v), font=("Segoe UI", 13, "bold"), bg=CARD, fg=TEXT).pack(anchor="w")

    tk.Label(root, text="Next 12 hours", font=("Segoe UI", 11, "bold"), bg=BG, fg=TEXT).pack(anchor="w", pady=(8, 4))
    _hourly_chart(root, d["hourly"]).pack(anchor="w")

    tk.Label(root, text="Next days", font=("Segoe UI", 11, "bold"), bg=BG, fg=TEXT).pack(anchor="w", pady=(12, 4))
    days = tk.Frame(root, bg=BG)
    days.pack(fill="x")
    for i, day in enumerate(d["daily"]):
        days.grid_columnconfigure(i, weight=1, uniform="d")
        card = tk.Frame(days, bg=CARD, padx=6, pady=8)
        card.grid(row=0, column=i, sticky="nsew", padx=3)
        tk.Label(card, text=day["label"], font=("Segoe UI", 10, "bold"), bg=CARD, fg=TEXT).pack()
        tk.Label(card, text=day["emoji"], font=(EMOJI, 22), bg=CARD, fg=TEXT).pack()
        tk.Label(card, text=f"{day['hi']}° / {day['lo']}°", font=("Segoe UI", 10), bg=CARD, fg=TEXT).pack()
        tk.Label(card, text=f"{day['pop']}% rain", font=("Segoe UI", 9), bg=CARD, fg=RAIN).pack()
