from collections import Counter

from src.data.clean_dataset import Place, clean_text, deduplicate, split_documents, validate


def test_clean_text_removes_markup_and_normalizes_unicode():
    assert clean_text(" <b>Cafe\u0301</b> [site](https://example.test) ") == "Café site"


def test_invalid_supplier_is_rejected():
    row = {
        "id": "casa_1", "name": "Supplier", "category": "restaurant", "subcategory": "restaurant_equipment_and_supply",
        "zone": "Maarif", "lat": 33.57, "lon": -7.63, "price_min_mad_est": 1, "price_max_mad_est": 2,
        "price_is_estimated": True, "sources": "test", "source_ids": "test:1", "visit_min": 30,
        "hours_verified": False, "popularity_score": 0.1, "meal_tags": [], "wheelchair": "unknown",
        "name_ar": None, "address": None, "phone": None, "website": None, "opening_hours": None, "fee": None,
        "section": None,
    }
    try:
        validate(row, Place)
    except ValueError:
        return
    raise AssertionError("supplier should be quarantined")


def test_near_duplicate_is_removed_and_splits_are_disjoint():
    base = {"id": "casa_1", "name": "Quiet Cafe", "category": "cafe", "lat": 33.57, "lon": -7.63,
            "source_ids": "a"}
    near = {**base, "id": "casa_2", "source_ids": "b", "lat": 33.5702, "lon": -7.6302}
    rejected, stats = [], Counter()
    kept = deduplicate([base, near], rejected, stats)
    assert len(kept) == 1 and stats["entity_duplicate"] == 1
    docs = [{"id": f"x{i}", "name": f"Place {i}", "kind": "place", "category": "cafe"} for i in range(12)]
    splits = split_documents(docs)
    assert sum(map(len, splits.values())) == 12
    assert not (set(x["id"] for x in splits["train"]) & set(x["id"] for x in splits["test"]))
