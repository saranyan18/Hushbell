"""Dashboard panels. A panel is a function render(window, data) registered under a kind name.
Tools open one with state.show_panel(kind, data) (or ToolResult(display=(kind, data)))."""
PANELS: dict = {}


def panel(kind: str):
    def deco(fn):
        PANELS[kind] = fn
        return fn
    return deco


from . import weather  # noqa: E402,F401  (registers the weather panel)
