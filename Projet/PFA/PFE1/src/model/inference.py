"""Only server-owned records and evidence may cross the generation boundary."""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

Index = Annotated[int, Field(strict=True, ge=0)]


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Index
    reasons: list[Index] = Field(min_length=1, max_length=2)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    picks: list[Pick] = Field(min_length=1, max_length=3)


def resolve_evidence(raw: str, candidates: list[tuple[dict, list[str]]]) -> list[dict[str, Any]]:
    try:
        picks = Selection.model_validate_json(raw).picks
    except ValidationError:
        return []
    result, used = [], set()
    for pick in picks:
        if pick.id >= len(candidates) or pick.id in used:
            return []
        card, evidence = candidates[pick.id]
        if any(i >= len(evidence) for i in pick.reasons):
            return []
        used.add(pick.id)
        result.append(
            dict(
                card,
                reason=" ".join(evidence[i] for i in dict.fromkeys(pick.reasons)),
                evidence_ids=[f"{card['id']}#{i}" for i in dict.fromkeys(pick.reasons)],
            )
        )
    return result


def infer(query: str):
    from .knowledge import catalog_index, release_path
    from .qa import answer_question
    from .runtime import configured_selector

    return answer_question(catalog_index(release_path()), query, configured_selector())


def normalized_text(value: str) -> str:
    import unicodedata

    return " ".join(unicodedata.normalize("NFC", value).split())
