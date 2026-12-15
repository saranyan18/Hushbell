"""Model backend: loads the LLM in-process with Hugging Face transformers and streams text.

To switch to another runtime (e.g. llama-cpp-python for GGUF), only this file changes:
just keep the `stream(messages, tools, stop)` function that yields text chunks.
"""
import threading

import torch
from transformers import (AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, StoppingCriteria,
                          StoppingCriteriaList, TextIteratorStreamer)
from transformers.utils import logging as hf_logging

import config
from agent import hardware

hf_logging.set_verbosity_error()
hf_logging.disable_progress_bar()

_dev = hardware.device()
_quant = hardware.pick_quant(config.QUANT, hardware.vram_gb())
_tok = AutoTokenizer.from_pretrained(config.MODEL_PATH)

_kwargs = {"device_map": _dev}
if _quant == "4bit":
    try:
        import bitsandbytes  # noqa: F401
    except ImportError:
        raise RuntimeError("4-bit mode needs bitsandbytes: python -m pip install bitsandbytes") from None
    _kwargs["quantization_config"] = BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16)
else:
    _kwargs["torch_dtype"] = torch.float16 if _dev == "cuda" else torch.float32

_model = AutoModelForCausalLM.from_pretrained(config.MODEL_PATH, **_kwargs)
print(f"[model] {config.MODEL_PATH} on {_dev.upper()} ({'4-bit' if _quant == '4bit' else 'full precision'})")


class _StopOnEvent(StoppingCriteria):
    """Lets the caller end generation early (e.g. once enough sentences have been produced)."""

    def __init__(self, event: threading.Event):
        self.event = event

    def __call__(self, input_ids, scores, **kwargs):
        return torch.full((input_ids.shape[0],), self.event.is_set(), dtype=torch.bool, device=input_ids.device)


def stream(messages: list, tools: list | None, stop: threading.Event | None = None):
    """Yield generated text chunks as they are produced. Set `stop` to end generation early."""
    inputs = _tok.apply_chat_template(
        messages, tools=tools or None, add_generation_prompt=True,
        return_tensors="pt", return_dict=True, enable_thinking=False,
    ).to(_model.device)
    if _dev == "cuda":
        print(f"[time] prompt {inputs['input_ids'].shape[1]} tokens, "
              f"VRAM reserved {torch.cuda.memory_reserved() / 1e9:.1f} GB")
    streamer = TextIteratorStreamer(_tok, skip_prompt=True, skip_special_tokens=True)
    kwargs = dict(**inputs, streamer=streamer, max_new_tokens=config.MAX_NEW_TOKENS,
                  do_sample=True, temperature=0.7, top_p=0.8)
    if stop is not None:
        kwargs["stopping_criteria"] = StoppingCriteriaList([_StopOnEvent(stop)])
    t = threading.Thread(target=_model.generate, kwargs=kwargs)
    t.start()
    yield from streamer
    t.join()