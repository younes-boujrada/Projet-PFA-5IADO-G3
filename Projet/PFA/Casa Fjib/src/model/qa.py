"""Closed-booking and unsupported requests abstain; answers are typed catalog projections."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .knowledge import ABSTAIN, MIN_SCORE, Index, tokens

SYSTEM = (
    "Answer only from the supplied Casa Fjib source record. Choose the requested field A-F "
    "or G for unsupported. Never infer a missing fact. The renderer must cite the exact record ID "
    'and output "Information not available in the dataset" when evidence is insufficient.'
)
FIELDS = ("location", "category", "hours", "price", "duration", "date", "unknown")
PATTERNS = (
    r"where|located|location|venue|neighbou?rhood|quartier|adresse|فين",
    r"category|type of place|kind of place|categorie",
    r"hours|opening|when.*open|horaires|ouvert",
    r"price|cost|budget|how much|prix|tarif|combien",
    r"duration|how long|minutes|duree|combien de temps",
    r"date|when.*scheduled|which day|when.*event",
)


def requested_field(query: str) -> str:
    text = " ".join(tokens(query))
    if re.search(
        r"live|right now|tomorrow|reserved|book me|rating|review|wifi|wi fi|stock|weather|phone number", text
    ):
        return "unknown"
    # Duration questions take precedence over a generic 'combien'.
    if re.search(PATTERNS[4], text):
        return "duration"
    return next((key for key, pattern in zip(FIELDS, PATTERNS) if re.search(pattern, text)), "unknown")


def fact(record: dict, field: str) -> str | None:
    f = record["facts"]
    if field == "location":
        return f.get("zone") or f.get("location")
    if field == "category":
        return f.get("category")
    if field == "hours":
        return f.get("opening_hours") if f.get("hours_verified") else None
    if field == "duration":
        return f"Estimated visit: {f['visit_min']} minutes" if f.get("visit_min") else None
    if field == "date":
        return f.get("date")
    if field == "price":
        if f.get("price_mad") is not None:
            return f"{f['price_mad']} MAD per ticket"
        if f.get("price_min_mad_est") is not None:
            return f"Estimated: {f['price_min_mad_est']}–{f['price_max_mad_est']} MAD"
    return None


def prompt(record: dict, query: str) -> str:
    return (
        SYSTEM
        + "\nRecord: "
        + record["name"]
        + " | "
        + record["category"]
        + "\nA location; B category; C opening hours; D price; E duration; F event date; G unavailable.\nQuestion: "
        + query
        + "\nField:"
    )


@dataclass
class Answer:
    answer: str = ABSTAIN
    source_id: str | None = None
    field: str | None = None
    confidence: float = 0.0


def render(record: dict, field: str, score: float) -> Answer:
    value = fact(record, field)
    if value is None:
        return Answer(confidence=score)
    return Answer(f"{value} [{record['id']}]", record["id"], field, score)


def retrieve_one(index: Index, query: str):
    ids = index.named(query)
    if len(ids) != 1:
        return None, 0.0
    hits = index.rank(query, set(ids), 1)
    if not hits or hits[0].score < MIN_SCORE:
        return None, (hits[0].score if hits else 0.0)
    return index.by_id[hits[0].id], hits[0].score


def answer_question(index: Index, query: str, selector=None) -> Answer:
    field = requested_field(query)
    if not query.strip() or field == "unknown":
        return Answer()
    record, score = retrieve_one(index, query)
    if record is None:
        return Answer(confidence=score)
    if selector is not None and selector.predict([prompt(record, query)])[0] != field:
        return Answer(confidence=score)
    return render(record, field, score)
