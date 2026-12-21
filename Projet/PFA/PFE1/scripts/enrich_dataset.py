"""Enrich casablanca_places.json with app sections, popularity proxy, visit durations,
and auxiliary data files (events.json, local_tips.json) for Casa Fjib.
"""
import json
import os
import re

import httpx

PROJ_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJ_DIR, "data")
PLACES_PATH = os.path.join(DATA_DIR, "casablanca_places.json")
EVENTS_PATH = os.path.join(DATA_DIR, "events.json")
TIPS_PATH = os.path.join(DATA_DIR, "local_tips.json")

SECTION_MAP = {
    "restaurant": "restaurants",
    "cafe": "restaurants",
    "fast_food": "restaurants",
    "museum": "museums",
    "attraction": "things_to_do",
    "park": "things_to_do",
    "beach": "things_to_do",
    "entertainment": "activities",
    "shopping": "activities",
    "bar": "activities",
    "nightclub": "activities",
    "accommodation": None,
}

VISIT_MIN_BY_CAT = {
    "museum": 55,
    "attraction": 45,
    "park": 40,
    "beach": 60,
    "restaurant": 60,
    "cafe": 35,
    "fast_food": 25,
    "shopping": 50,
    "entertainment": 75,
    "bar": 60,
    "nightclub": 90,
    "accommodation": 30,
}

LOCAL_TIPS = {
    "Old Medina": "Bargaining is expected in souk alleys; opening quotes are often 3-5x the local price.",
    "Habous": "Artisan shops in Quartier Habous generally use fixed prices; known for traditional pastries.",
    "Ain Diab": "Unofficial parking attendants may ask for a tip near the Corniche; 5-10 MAD is customary.",
    "Anfa/Corniche": "Breezy Atlantic promenade; best visited near sunset with light wind protection.",
    "Casa Port/Centre": "Major tram T1 and train hub (Casa-Port); watch bags in crowded intersections.",
    "Maarif": "Busy shopping district; high pedestrian traffic and cafés open late.",
    "Gauthier": "Walkable art galleries, bistrots, and proximity to Parc de la Ligue Arabe.",
    "Racine": "Upscale dining and cafes; prices tend toward the upper end of category estimates.",
    "Bouskoura": "Forest trails and golf clubs; best reached by car or Grand Taxi rather than on foot.",
}


def compute_popularity(poi: dict) -> float:
    """Compute a deterministic [0.1, 1.0] popularity/completeness proxy from real metadata."""
    score = 0.25
    sources = str(poi.get("sources", ""))
    if "osm" in sources and "overture" in sources:
        score += 0.35  # Cross-source corroborated
    elif "osm" in sources:
        score += 0.20
    else:
        score += 0.10

    for field, bonus in (
        ("website", 0.12),
        ("opening_hours", 0.10),
        ("phone", 0.08),
        ("address", 0.05),
        ("name_ar", 0.05),
    ):
        if poi.get(field):
            score += bonus
    return round(min(1.0, score), 3)


def infer_meal_tags(poi: dict) -> list[str]:
    """Conservatively derive Breakfast/Brunch or Lunch/Dinner confirmation from hours/subcategory."""
    cat = poi.get("category")
    if cat not in ("restaurant", "cafe", "fast_food"):
        return []
    sub = str(poi.get("subcategory") or "").lower()
    hours = str(poi.get("opening_hours") or "").lower()
    name = str(poi.get("name") or "").lower()
    tags: list[str] = []

    # Confirmed morning offer from cafe/bakery/pastry or explicit early opening hours (< 11:00)
    early_match = re.search(r"\b(0[6-9]|10):\d{2}", hours)
    if cat == "cafe" or any(k in sub or k in name for k in ("bakery", "patisserie", "pâtisserie", "brunch", "breakfast")) or early_match:
        tags.append("breakfast_brunch")

    # Confirmed lunch/dinner offer from restaurant/fast_food or explicit afternoon/evening hours
    late_match = re.search(r"\b(1[2-9]|2[0-3]):\d{2}", hours)
    if cat in ("restaurant", "fast_food") or late_match:
        tags.append("lunch_dinner")
    return tags


def fetch_wikidata_museum_fees() -> dict[str, int]:
    """Best-effort SPARQL lookup for Casablanca museum admission fees (CC0). Never fabricates."""
    query = """
    SELECT ?itemLabel ?fee WHERE {
      ?item wdt:P31/wdt:P279* wd:Q33506 ;
            wdt:P131 wd:Q35036 ;
            wdt:P2555 ?fee .
      SERVICE wikibase:label { bd:serviceParam wikibase:language "fr,en". }
    }
    """
    try:
        r = httpx.get(
            "https://query.wikidata.org/sparql",
            params={"query": query, "format": "json"},
            headers={"User-Agent": "CasaFjib-PFA/1.0 (academic student project)"},
            timeout=6.0,
        )
        r.raise_for_status()
        fees: dict[str, int] = {}
        for row in r.json().get("results", {}).get("bindings", []):
            label = row.get("itemLabel", {}).get("value", "").lower().strip()
            try:
                val = int(float(row["fee"]["value"]))
                if label and 0 <= val <= 500:
                    fees[label] = val
            except (KeyError, ValueError):
                continue
        return fees
    except Exception as exc:
        print(f"[enrich] Wikidata SPARQL skipped ({exc})")
        return {}


def main():
    with open(PLACES_PATH, "r", encoding="utf-8") as f:
        places = json.load(f)

    wiki_fees = fetch_wikidata_museum_fees()
    wiki_patched = 0

    for p in places:
        cat = p["category"]
        p["section"] = SECTION_MAP.get(cat)
        p["visit_min"] = VISIT_MIN_BY_CAT.get(cat, 45)
        p["hours_verified"] = bool(p.get("opening_hours"))
        p["popularity_score"] = compute_popularity(p)
        p["meal_tags"] = infer_meal_tags(p)
        if "wheelchair" not in p:
            p["wheelchair"] = "unknown"

        if cat == "museum" and wiki_fees:
            lname = p["name"].lower()
            for wlabel, fee in wiki_fees.items():
                if wlabel in lname or lname in wlabel:
                    p["price_min_mad_est"] = fee
                    p["price_max_mad_est"] = fee
                    p["price_is_estimated"] = False
                    wiki_patched += 1
                    break

    with open(PLACES_PATH, "w", encoding="utf-8") as f:
        json.dump(places, f, ensure_ascii=False, indent=2)

    if not os.path.exists(EVENTS_PATH):
        with open(EVENTS_PATH, "w", encoding="utf-8") as f:
            json.dump([], f, ensure_ascii=False, indent=2)

    with open(TIPS_PATH, "w", encoding="utf-8") as f:
        json.dump(LOCAL_TIPS, f, ensure_ascii=False, indent=2)

    assert len(places) == 4946, f"Expected 4946 POIs, got {len(places)}"
    assert all("section" in p and "popularity_score" in p for p in places)
    print(f"Enriched {len(places)} POIs (Wikidata fees patched: {wiki_patched}).")


if __name__ == "__main__":
    main()
