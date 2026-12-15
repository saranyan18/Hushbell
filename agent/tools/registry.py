"""Tool registry. Decorate a function with @tool(...) and it is available to the LLM."""
from dataclasses import dataclass
from typing import Callable


@dataclass
class ToolResult:
    text: str = ""                    # what the LLM sees
    speak: str | None = None          # read aloud verbatim
    display: tuple | None = None      # (panel_kind, data) opened on the dashboard
    final: bool = False               # True = end the turn here, no further LLM round


TOOLS: list[dict] = []            # schemas sent to the LLM
_FUNCS: dict[str, Callable] = {}  # name -> function
_ACK: dict[str, bool] = {}        # does the butler say "Certainly, sir." before running this tool?


def tool(name: str, description: str, parameters: dict | None = None, ack: bool = True):
    """Register a tool. Signature: fn(speaker, **args) -> str | ToolResult.
    ack=False for tools that announce themselves or are instant."""
    schema = parameters or {"type": "object", "properties": {}}

    def deco(fn: Callable) -> Callable:
        TOOLS.append({"type": "function",
                      "function": {"name": name, "description": description, "parameters": schema}})
        _FUNCS[name] = fn
        _ACK[name] = ack
        return fn

    return deco


def wants_ack(name: str) -> bool:
    return _ACK.get(name, False)


def run_tool(name: str, args: dict, speaker) -> ToolResult:
    fn = _FUNCS.get(name)
    if fn is None:
        return ToolResult(text=f"Unknown tool: {name}")
    try:
        out = fn(speaker, **(args or {}))
    except Exception as e:  # network errors, bad args, rate limits
        print(f"[tool error] {name}: {e}")
        speaker.say("I'm afraid that did not go through.")
        return ToolResult(text=f"Tool error: {e}")
    return out if isinstance(out, ToolResult) else ToolResult(text=str(out))
