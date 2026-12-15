"""Importing a tool module registers it. To add a tool, create a file here and import it below."""
from .registry import TOOLS, ToolResult, run_tool, wants_ack  # noqa: F401
from . import web, papers, clock, weather  # noqa: F401
