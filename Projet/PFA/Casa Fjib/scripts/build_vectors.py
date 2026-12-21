"""Pre-compute L2-normalized multilingual embeddings for all 4,946 POIs."""
import json
import os
import time

import numpy as np
from sentence_transformers import SentenceTransformer

PROJ_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJ_DIR, "data")
PLACES_PATH = os.path.join(DATA_DIR, "casablanca_places.json")
VECTORS_PATH = os.path.join(DATA_DIR, "poi_vectors.npy")
MODEL_NAME = os.getenv("EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2")


def main():
    t0 = time.perf_counter()
    with open(PLACES_PATH, "r", encoding="utf-8") as f:
        places = json.load(f)

    texts = [
        f"{p['name']} | {p.get('name_ar') or ''} | {p['category']} | {p['subcategory']} | {p['zone']}"
        for p in places
    ]

    print(f"Loading {MODEL_NAME} on CPU...")
    model = SentenceTransformer(MODEL_NAME, device="cpu")
    vectors = model.encode(texts, batch_size=128, show_progress_bar=False, normalize_embeddings=True)
    vectors = np.asarray(vectors, dtype=np.float32)

    np.save(VECTORS_PATH, vectors)
    elapsed = time.perf_counter() - t0
    assert vectors.shape[0] == len(places)
    print(f"Saved {VECTORS_PATH} shape={vectors.shape} in {elapsed:.1f}s")


if __name__ == "__main__":
    main()
