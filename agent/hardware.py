"""GPU helpers shared by the speech-to-text, language model and voice."""
import config


def device() -> str:
    import torch
    if config.DEVICE in ("cuda", "cpu"):
        return config.DEVICE
    return "cuda" if torch.cuda.is_available() else "cpu"


def vram_gb() -> float | None:
    import torch
    if not torch.cuda.is_available():
        return None
    return torch.cuda.get_device_properties(0).total_memory / 1e9


def pick_quant(setting: str, vram: float | None) -> str:
    """'auto': full fp16 only if the card has room (a 4B model needs ~8.5 GB); otherwise 4-bit (~3 GB)."""
    if setting != "auto":
        return setting
    if vram is None or vram >= 12:
        return "none"
    return "4bit"


def report() -> None:
    import torch
    if not torch.cuda.is_available():
        print("[gpu] no CUDA GPU visible to torch: everything runs on the CPU")
        return
    used = torch.cuda.memory_allocated() / 1e9
    print(f"[gpu] {torch.cuda.get_device_name(0)}: {used:.1f} GB used by the butler of {vram_gb():.1f} GB total")
