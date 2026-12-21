"""Versioned local catalog, BM25 postings and cosine retrieval over real records."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
import threading
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ABSTAIN = "Information not available in the dataset"
MIN_SCORE = 0.36
MODEL = os.getenv("ASSISTANT_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
log = logging.getLogger(__name__)


def tokens(text: str) -> list[str]:
    return re.findall(
        r"[^\W_]+",
        "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)),
    )


def release_path(root: Path | None = None) -> Path:
    root = root or ROOT / "data" / "processed"
    version = (root / "CURRENT").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"v1-[0-9a-f]{12}", version):
        raise ValueError("invalid release pointer")
    return root / version


def verified_file(release: Path, name: str) -> Path:
    path = release / name
    manifest = json.loads((release / "manifest.json").read_text(encoding="utf8"))
    if (
        manifest["version"] != release.name
        or hashlib.sha256(path.read_bytes()).hexdigest() != manifest["sha256"][name]
    ):
        raise ValueError("catalog integrity check failed: " + name)
    return path


def documents(release: Path, split: str) -> list[dict]:
    return [
        json.loads(s)
        for s in verified_file(release, split + ".jsonl").read_text(encoding="utf8").splitlines()
    ]


@lru_cache(maxsize=1)
def embedding_model():
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(min(4, torch.get_num_threads()))
    return SentenceTransformer(MODEL, device="cpu", local_files_only=True)


@dataclass(frozen=True)
class Hit:
    id: str
    score: float
    dense: float
    bm25: float


class Index:
    def __init__(self, release: Path):
        self.release = release
        self.docs = [r for split in ("train", "validation", "test") for r in documents(release, split)]
        self.by_id = {r["id"]: r for r in self.docs}
        self.names = defaultdict(list)
        self.postings = defaultdict(list)
        self.texts = []
        lengths = []
        for i, r in enumerate(self.docs):
            f = r["facts"]
            name = " ".join(tokens(r["name"]))
            self.names[name].append(r["id"])
            text = " | ".join(
                str(x)
                for x in [
                    r["name"],
                    r["category"],
                    f.get("subcategory"),
                    f.get("zone") or f.get("location"),
                    f.get("address"),
                    " ".join(f.get("meal_tags", [])),
                    f.get("date"),
                ]
                if x
            )
            self.texts.append(text)
            words = tokens(text) + tokens(r["name"])
            lengths.append(len(words))
            for word, n in Counter(words).items():
                self.postings[word].append((i, n))
        self.length = np.asarray(lengths)
        self.vectors = None
        self.lock = threading.Lock()
        self._dense_failed = False

    def dense_index(self) -> np.ndarray:
        with self.lock:
            if self.vectors is None:
                cache = Path(os.getenv("CASA_INDEX_CACHE", str(Path.home() / ".cache" / "casa-fjib")))
                cache.mkdir(parents=True, exist_ok=True)
                path = cache / (
                    self.release.name + "-" + hashlib.sha256(MODEL.encode()).hexdigest()[:12] + ".npy"
                )
                if path.exists():
                    self.vectors = np.load(path, allow_pickle=False)
                else:
                    vec = embedding_model().encode(
                        self.texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False
                    )
                    with tempfile.NamedTemporaryFile(dir=cache, delete=False) as tmp:
                        np.save(tmp, vec)
                    os.replace(tmp.name, path)
                    self.vectors = vec
            return self.vectors

    def rank(self, query: str, ids: set[str] | None = None, limit: int = 8) -> list[Hit]:
        if not query.strip():
            return []
        terms = tokens(query)
        n = len(self.docs)
        bm = np.zeros(n)
        norm_len = 1.2 * (0.25 + 0.75 * self.length / self.length.mean())
        for t in set(terms):
            posts = self.postings.get(t, [])
            if not posts:
                continue
            indices, tf = np.asarray(posts).T
            bm[indices] += (
                np.log1p((n - len(posts) + 0.5) / (len(posts) + 0.5)) * tf * 2.2 / (tf + norm_len[indices])
            )
        bm25_norm = bm / (bm + 5)
        dense = np.zeros(n)
        if not self._dense_failed:
            try:
                dense = self.dense_index() @ embedding_model().encode(
                    [query], normalize_embeddings=True, show_progress_bar=False
                )[0]
            except Exception as exc:
                # Cold/offline machine without the embedding model: degrade to BM25-only
                # instead of failing every assistant request.
                self._dense_failed = True
                log.warning("dense_retrieval_unavailable error=%s", str(exc)[:120])
        if self._dense_failed:
            scores = bm25_norm
        else:
            scores = 0.55 * np.maximum(0, dense) + 0.45 * bm25_norm
        idx = np.argsort(-scores, kind="stable")
        result = []
        for i in idx:
            k = self.docs[i]["id"]
            if ids is not None and k not in ids:
                continue
            result.append(Hit(k, float(scores[i]), float(dense[i]), float(bm[i])))
            if len(result) == limit:
                break
        return result

    def named(self, query: str) -> list[str]:
        words = tokens(query)
        for size in range(min(18, len(words)), 0, -1):
            matches = set()
            for start in range(len(words) - size + 1):
                phrase = " ".join(words[start : start + size])
                if phrase not in {"cafe", "restaurant", "casablanca", "park", "museum"}:
                    matches.update(self.names.get(phrase, []))
            if matches:
                return sorted(matches)
        return []


@lru_cache(maxsize=2)
def catalog_index(release: Path) -> Index:
    return Index(release)
