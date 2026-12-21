import asyncio

import pytest
from pydantic import ValidationError

from backend.assistant import Question, recommend
from src.model.inference import normalized_text, resolve_evidence

CANDIDATES = [({"id": "poi-1"}, ["Hours unknown."])]


@pytest.mark.parametrize(
    "value",
    [
        "{}",
        "not-json",
        '{"picks":[{"id":true,"reasons":[0]}]}',
        '{"picks":[{"id":0,"reasons":[9]}]}',
        '{"picks":[{"id":0,"reasons":[0],"price":0}]}',
    ],
)
def test_rejects_invalid_generation(value):
    assert resolve_evidence(value, CANDIDATES) == []


def test_resolves_only_catalog_text():
    result = resolve_evidence('{"picks":[{"id":0,"reasons":[0]}]}', CANDIDATES)
    assert result == [{"id": "poi-1", "reason": "Hours unknown.", "evidence_ids": ["poi-1#0"]}]


def test_unicode_preprocessing():
    assert normalized_text(" Cafe\u0301 \n المعاريف  ") == "Café المعاريف"


def test_empty_input():
    with pytest.raises(ValidationError):
        Question(message="")


def test_unrelated_request_abstains():
    from types import SimpleNamespace

    result = asyncio.run(recommend(Question(message="book a flight to Paris"), SimpleNamespace(pois=[])))
    assert result["cards"] == []
