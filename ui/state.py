"""Thread-safe shared state. Worker threads write to it; the window reads it ~30x per second."""
import queue
import threading


class State:
    def __init__(self):
        self._lock = threading.Lock()
        self.status = "loading"      # loading | listening | transcribing | thinking | searching | error
        self.detail = "Starting up..."
        self.mic_level = 0.0         # mic RMS while listening (plain floats: atomic enough)
        self.out_level = 0.0         # speaker RMS while the butler is talking
        self.should_quit = False
        self.typed: queue.Queue = queue.Queue()   # lines typed into the window
        self.panel = None            # (kind, data) of the dashboard to show
        self.panel_version = 0

    def set_status(self, status: str, detail: str = ""):
        with self._lock:
            self.status, self.detail = status, detail

    def snapshot(self):
        with self._lock:
            return self.status, self.detail

    def submit(self, text: str):
        """Called by the window when the user types a request."""
        self.typed.put(text)

    def show_panel(self, kind: str, data: dict):
        """Ask the window to open/update a dashboard of the given kind."""
        with self._lock:
            self.panel = (kind, data)
            self.panel_version += 1

    def panel_snapshot(self):
        with self._lock:
            return self.panel_version, self.panel


state = State()
