"""The LoRA selector is optional. Inference without adapters remains local and extractive."""

import os
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def configured_selector():
    path = os.getenv("CASA_SELECTOR_ADAPTER")
    if not path:
        return None
    from .train import BASE, Selector

    return Selector(os.getenv("CASA_SELECTOR_BASE", BASE), Path(path))
