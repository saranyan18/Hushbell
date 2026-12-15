"""Example of a minimal tool: current date and time (no network needed)."""
from datetime import datetime

from .registry import tool


@tool("get_current_time", "Get the current local date and time.", ack=False)
def get_current_time(speaker) -> str:
    return datetime.now().strftime("%A, %d %B %Y, %H:%M")
