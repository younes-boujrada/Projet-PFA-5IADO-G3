"""Build an immutable, source-traceable retrieval release: python -m src.data.clean_dataset."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import logging
import os
import re
import tempfile
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Literal, Self

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from scipy.spatial import cKDTree

from backend.schemas import ALLOWED_CATEGORIES
from src.model.inference import normalized_text

ROOT = Path(__file__).resolve().parents[2]
ZONES = [
    "Maarif",
    "Gauthier",
    "Racine",
    "Anfa/Corniche",
    "Ain Diab",
    "Old Medina",
    "Habous",
    "Californie",
    "Sidi Maarouf",
    "Ain Sebaa",
    "Hay Hassani",
    "Bouskoura",
    "Casa Port/Centre",
]
log = logging.getLogger("casafjib.quality")


def clean_text(value: str) -> str:
    value = re.sub(r"</?[A-Za-z][^>]*>", " ", html.unescape(value))
    value = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", value)
    value = normalized_text(value.replace("**", "").replace("__", ""))
    if "\ufffd" in value or re.search(r"(?:Ã[\x80-\xbf]|â€|Ø§)|[\x00-\x08\x0b\x0c\x0e-\x1f]", value):
        raise ValueError("encoding damage or control character")
    return value


def key(text: str) -> str:
    return " ".join(
        re.findall(
            r"[^\W_]+",
            "".join(
                c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)
            ),
        )
    )


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Place(Record):
    id: str = Field(pattern=r"^casa_\d+$")
    name: str = Field(min_length=2)
    name_ar: str | None
    category: str
    subcategory: str
    zone: str
    lat: float = Field(ge=33.45, le=33.68)
    lon: float = Field(ge=-7.75, le=-7.45)
    address: str | None
    phone: str | None
    website: str | None
    opening_hours: str | None
    fee: str | None
    price_min_mad_est: int = Field(ge=0)
    price_max_mad_est: int = Field(ge=0)
    price_is_estimated: bool
    sources: str = Field(min_length=1)
    source_ids: str = Field(min_length=1)
    section: str | None
    visit_min: int = Field(gt=0, le=1440)
    hours_verified: bool
    popularity_score: float = Field(ge=0, le=1)
    meal_tags: list[Literal["breakfast_brunch", "lunch_dinner"]]
    wheelchair: str

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.category not in ALLOWED_CATEGORIES or self.zone not in ZONES:
            raise ValueError("unknown category or zone")
        if self.price_min_mad_est > self.price_max_mad_est or (
            self.hours_verified and not self.opening_hours
        ):
            raise ValueError("contradictory price or hours")
        if not key(self.name) or self.name.endswith(("...", "…")):
            raise ValueError("missing or truncated name")
        if self.subcategory == "restaurant_equipment_and_supply":
            raise ValueError("supplier labelled as dining")
        return self


class Event(Record):
    title: str = Field(min_length=2)
    category: str
    date: str
    end_date: str | None = None
    location: str = Field(min_length=2)
    source: str = Field(min_length=1)
    url: str = Field(pattern=r"^https?://[^\s/]+")
    price_mad: float | None = Field(default=None, ge=0)
    time: str | None = None
    lat: float | None = Field(default=None, ge=33.45, le=33.68)
    lon: float | None = Field(default=None, ge=-7.75, le=-7.45)

    @model_validator(mode="after")
    def dates(self) -> Self:
        self.date = date.fromisoformat(self.date).isoformat()
        self.end_date = date.fromisoformat(self.end_date or self.date).isoformat()
        if self.end_date < self.date or (self.lat is None) != (self.lon is None):
            raise ValueError("contradictory event dates or coordinates")
        return self


def validate(raw: Any, schema: type[Record]) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("expected an object")
    data = {k: clean_text(v) if isinstance(v, str) else v for k, v in raw.items()}
    if "category" in data and isinstance(data["category"], str):
        data["category"] = data["category"].casefold()
    if schema is Place and isinstance(data.get("zone"), str):
        data["zone"] = next((z for z in ZONES if key(z) == key(data["zone"])), data["zone"])
    return schema.model_validate(data).model_dump(exclude_none=(schema is Event))


def cosine(left: str, right: str) -> float:
    def grams(s: str) -> Counter:
        s = " " + s + " "
        return Counter(s[i : i + 3] for i in range(len(s) - 2))

    a, b = grams(left), grams(right)
    return sum(v * b[k] for k, v in a.items()) / max(
        1, (sum(x * x for x in a.values()) * sum(x * x for x in b.values())) ** 0.5
    )


class Groups:
    def __init__(self, size: int):
        self.parents = list(range(size))

    def root(self, i: int) -> int:
        while self.parents[i] != i:
            self.parents[i] = self.parents[self.parents[i]]
            i = self.parents[i]
        return i

    def join(self, i: int, j: int) -> None:
        i, j = self.root(i), self.root(j)
        self.parents[max(i, j)] = min(i, j)


def deduplicate(rows: list[dict], rejected: list, stats: Counter) -> list[dict]:
    if not rows:
        return []
    groups = Groups(len(rows))
    names = [key(r["name"]) for r in rows]
    seen = {}
    for i, r in enumerate(rows):
        for identifier in [r["id"], *r["source_ids"].split(",")]:
            if identifier in seen:
                groups.join(i, seen[identifier])
            seen[identifier] = i
    # Local metric projection over the small Casablanca bounding box (metres).
    xy = [(r["lat"] * 111100, r["lon"] * 92800) for r in rows]
    for i, j in sorted(cKDTree(xy).query_pairs(100)):
        if rows[i]["category"] == rows[j]["category"] and (
            names[i] == names[j] or cosine(names[i], names[j]) >= 0.90
        ):
            groups.join(i, j)
    output = []
    for i, r in enumerate(rows):
        rep = groups.root(i)
        if rep == i:
            output.append(r)
        else:
            kind = "exact_duplicate" if rows[rep] == r else "entity_duplicate"
            stats[kind] += 1
            rejected.append(dict(reason=kind, canonical_id=rows[rep]["id"], record=r))
    return output


def split_documents(docs: list[dict]) -> dict[str, list[dict]]:
    buckets = {s: [] for s in ("train", "validation", "test")}
    # Group same-name branches even when spatially distinct; no alias crosses a split.
    aliases = defaultdict(list)
    for d in docs:
        aliases[key(d["name"])].append(d)
    strata = defaultdict(list)
    for alias, group in aliases.items():
        stratum = Counter(
            "event" if x["kind"] == "event" else "place:" + x["category"] for x in group
        ).most_common(1)[0][0]
        strata[stratum].append((alias, group))
    for groups in strata.values():
        total = sum(len(g) for _, g in groups)
        counts = dict.fromkeys(buckets, 0)
        ordered = sorted(groups, key=lambda x: hashlib.sha256(x[0].encode()).digest())
        for i, (_, group) in enumerate(ordered):
            empty = [s for s in buckets if counts[s] == 0]
            choices = empty if len(ordered) - i == len(empty) and len(ordered) >= 3 else buckets
            target = max(
                choices, key=lambda s: total * ({"train": 0.8, "validation": 0.1, "test": 0.1}[s]) - counts[s]
            )
            buckets[target].extend(group)
            counts[target] += len(group)
    return buckets


def profile(rows: list, retain: bool = False) -> dict:
    keys = sorted({k for row in rows if isinstance(row, dict) for k in row})
    return {
        "rows": len(rows),
        "fields": keys,
        "missing": {k: sum(not isinstance(r, dict) or r.get(k) in (None, "") for r in rows) for k in keys},
        "exact_duplicate_rows": len(rows)
        - len({json.dumps(r, sort_keys=True, ensure_ascii=False, default=str) for r in rows}),
        "schema_shapes": dict(
            Counter(",".join(sorted(r)) if isinstance(r, dict) else type(r).__name__ for r in rows)
        ),
        "replacement_characters": sum("\ufffd" in str(r) for r in rows),
    }


def inventory(root: Path) -> dict:
    import openpyxl

    result = {}
    for folder in (root, root / "data", root / "eval"):
        for f in sorted(folder.glob("*")):
            if not f.is_file() or f.suffix not in {".json", ".csv", ".xlsx", ".txt", ".npy"}:
                continue
            if f.suffix == ".json":
                data = json.loads(f.read_text(encoding="utf-8-sig"))
                rows = data if isinstance(data, list) else [{"key": k, "value": v} for k, v in data.items()]
            elif f.suffix == ".csv":
                with f.open(encoding="utf-8-sig", newline="") as stream:
                    rows = list(csv.DictReader(stream))
            elif f.suffix == ".xlsx":
                book = openpyxl.load_workbook(f, read_only=True, data_only=True)
                try:
                    values = iter(book.active.values)
                    header = list(next(values))
                    rows = [dict(zip(header, row)) for row in values]
                finally:
                    book.close()
            elif f.suffix == ".npy":
                a = np.load(f, mmap_mode="r")
                rows = []
                result[str(f.relative_to(root))] = {
                    "shape": list(a.shape),
                    "nonfinite": int((~np.isfinite(a)).sum()),
                }
                continue
            else:
                rows = f.read_text(encoding="utf-8-sig").splitlines()
            result[f.relative_to(root).as_posix()] = profile(rows)
    return result


def build(root: Path, output: Path) -> Path:
    report = inventory(root)
    raw_dir = root / "data"
    rejects = []
    stats = Counter()
    clean = {}
    for file, schema in [("casablanca_places", Place), ("events", Event)]:
        rows = json.loads((raw_dir / (file + ".json")).read_text(encoding="utf-8-sig"))
        valid = []
        for i, r in enumerate(rows):
            try:
                valid.append(validate(r, schema))
            except (ValidationError, ValueError) as exc:
                rejects.append({"source": file, "row": i + 1, "reason": str(exc), "record": r})
                stats["invalid_" + file] += 1
        if schema is Place:
            valid = deduplicate(valid, rejects, stats)
        else:
            seen = set()
            events = []
            for e in valid:
                identity = (key(e["title"]), e["date"], key(e["location"]))
                if identity in seen:
                    stats["duplicate_event"] += 1
                    rejects.append({"record": e, "reason": "duplicate_event"})
                else:
                    events.append(e)
                    seen.add(identity)
            valid = events
        clean[file] = valid
    docs = [
        {"id": p["id"], "name": p["name"], "category": p["category"], "kind": "place", "facts": p}
        for p in clean["casablanca_places"]
    ]
    docs += [
        {"id": e["url"], "name": e["title"], "category": e["category"], "kind": "event", "facts": e}
        for e in clean["events"]
    ]
    splits = split_documents(docs)
    diag = {
        "sources": report,
        "canonical_input": "data/casablanca_places.json and data/events.json",
        "removed": dict(stats),
        "accepted": {k: len(v) for k, v in clean.items()},
        "splits": {k: dict(Counter(d["kind"] + ":" + d["category"] for d in v)) for k, v in splits.items()},
        "checks": "Strict types, Greater Casablanca bounds, nonnegative ordered prices, verified hours, known zone/category, entity-source and spatial trigram deduplication. Raw confidence scores are absent.",
    }
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        stage = Path(temp) / "release"
        stage.mkdir()
        for k, v in {**clean, "quality_report": diag, "rejected_records": rejects}.items():
            (stage / (k + ".json")).write_text(
                json.dumps(v, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
            )
        for k, records in splits.items():
            (stage / (k + ".jsonl")).write_text(
                "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in records), encoding="utf8"
            )
        hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(stage.iterdir())}
        version = "v1-" + hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:12]
        (stage / "manifest.json").write_text(
            json.dumps({"version": version, "sha256": hashes}, indent=2), encoding="utf8"
        )
        release = output / version
        if not release.exists():
            stage.rename(release)
        pointer = Path(temp) / "current"
        pointer.write_text(version, encoding="ascii")
        os.replace(pointer, output / "CURRENT")
    log.info("catalog_release version=%s accepted=%d rejected=%d", version, len(docs), len(rejects))
    return release


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "processed")
    print(build(ROOT, parser.parse_args().output))
