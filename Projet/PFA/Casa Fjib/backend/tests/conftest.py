"""Shared pytest setup: deterministic, offline, no background model warmup."""
import os

os.environ.setdefault("DISABLE_PUBLIC_OSRM", "1")
os.environ.setdefault("DISABLE_SEMANTIC_SEARCH", "1")
os.environ.setdefault("DISABLE_WEATHER", "1")
os.environ.setdefault("DISABLE_EVENTS_LIVE", "1")
os.environ.setdefault("PRELOAD_MODELS", "0")
# Point Ollama at a closed local port so the grounded-generation fallback returns immediately.
os.environ.setdefault("OLLAMA_BASE_URL", "http://127.0.0.1:9")

import pytest


@pytest.fixture(autouse=True)
def _clear_module_caches():
    """Keep module-level caches/rate buckets from leaking between tests."""
    from backend import llm_client, main, tools

    main._RATE_BUCKETS.clear()
    main._FEEDBACK_BUCKETS.clear()
    main._ASSISTANT_BUCKETS.clear()
    main._ITINERARY_STORE.clear()
    llm_client._INTENT_CACHE.clear()
    tools._ROUTE_CACHE.clear()
    tools._QUERY_VEC_CACHE.clear()
    tools._WEATHER_CACHE = (None, 0.0)
    tools._EVENTS_CACHE = ([], 0.0)
    from backend import assistant as assistant_mod

    assistant_mod._OLLAMA_DOWN_UNTIL = 0.0
    yield
