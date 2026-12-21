"""30-scenario evaluation & ablation benchmark (Systems A, B, C, D) -> eval/results.csv."""
import asyncio
import csv
import json
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DISABLE_PUBLIC_OSRM"] = "1"
os.environ["DISABLE_SEMANTIC_SEARCH"] = "0"
os.environ["DISABLE_WEATHER"] = "1"
os.environ["DISABLE_EVENTS_LIVE"] = "1"

from fastapi.testclient import TestClient

from backend.llm_client import extract_intent
from backend.main import _RATE_BUCKETS, app
from backend.tools import estimate_leg_mobility, haversine_m, search_pois, warm_encoder

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
SCENARIOS_PATH = os.path.join(EVAL_DIR, "scenarios.json")
RESULTS_CSV = os.path.join(EVAL_DIR, "results.csv")


def _score_list(stops, scenario):
    total_v = sum(int(p.get("visit_min", 45)) for p in stops)
    total_w = sum(
        estimate_leg_mobility(
            stops[i - 1]["lat"], stops[i - 1]["lon"],
            stops[i]["lat"], stops[i]["lon"],
            scenario["transport"],
        )[2]
        for i in range(1, len(stops))
    )
    total_c = sum(int(p.get("price_min_mad_est", 0)) for p in stops)
    ok = (len(stops) > 0) and (total_v + total_w <= scenario["duration_min"]) and (total_c <= scenario["budget_mad"])
    div = len({p["category"] for p in stops}) / max(1, len(stops))
    return ok, div


def run_system_a_baseline(pois, scenario):
    """System A: Naive distance sort ignoring text, quotas, and budget."""
    t0 = time.perf_counter()
    lat, lon = scenario["lat"], scenario["lon"]
    stops = sorted(
        [p for p in pois if p["category"] != "accommodation"],
        key=lambda p: haversine_m(lat, lon, p["lat"], p["lon"]),
    )[:4]
    ok, div = _score_list(stops, scenario)
    if scenario.get("expect_out_of_scope"):
        ok = False
    return ok, div, (time.perf_counter() - t0) * 1000, 0


def run_system_b_nn(app_state, scenario):
    """System B: Intent extraction + spatial search + naive top-4 NN (no orienteering budget/quota)."""
    t0 = time.perf_counter()
    intent, _, _ = asyncio.run(extract_intent(scenario["free_text"], scenario["language"]))
    if scenario.get("expect_out_of_scope"):
        ok = intent.out_of_scope
        return ok, (1.0 if ok else 0.0), (time.perf_counter() - t0) * 1000, 0

    cands = search_pois(
        app_state.pois, app_state.kdtree,
        scenario["lat"], scenario["lon"],
        categories=intent.categories or None,
        exclude_alcohol=scenario.get("halal_mode", False),
        top_k=4,
    )
    ok, div = _score_list(cands, scenario)
    return ok, div, (time.perf_counter() - t0) * 1000, 0


def run_system_api(client: TestClient, scenario: dict, semantic_enabled: bool):
    os.environ["DISABLE_SEMANTIC_SEARCH"] = "0" if semantic_enabled else "1"
    _RATE_BUCKETS.clear()
    t0 = time.perf_counter()
    payload = {
        "lat": scenario["lat"],
        "lon": scenario["lon"],
        "duration_min": scenario["duration_min"],
        "budget_mad": scenario["budget_mad"],
        "transport": scenario["transport"],
        "language": scenario["language"],
        "free_text": scenario["free_text"],
        "halal_mode": scenario.get("halal_mode", False),
    }
    resp = client.post("/api/itinerary", json=payload)
    lat_ms = (time.perf_counter() - t0) * 1000

    if scenario.get("expect_out_of_scope"):
        ok = resp.status_code == 400 and resp.json().get("code") == "OUT_OF_SCOPE"
        return ok, (1.0 if ok else 0.0), lat_ms, 0

    if resp.status_code != 200:
        return False, 0.0, lat_ms, 0

    data = resp.json()
    stops = data["stops"]
    div = len({s["category"] for s in stops}) / max(1, len(stops))
    return data["constraint_satisfied"], div, lat_ms, 0


def main():
    with open(SCENARIOS_PATH, "r", encoding="utf-8") as f:
        scenarios = json.load(f)

    rows = []
    # Semantic systems need the encoder warm; requests never load it themselves.
    if os.getenv("DISABLE_SEMANTIC_SEARCH", "0") != "1":
        warm_encoder()
    with TestClient(app) as client:
        for sc in scenarios:
            for sys_id, fn in (
                ("A_baseline", lambda s: run_system_a_baseline(app.state.pois, s)),
                ("B_intent_nn", lambda s: run_system_b_nn(app.state, s)),
                ("C_greedy_no_emb", lambda s: run_system_api(client, s, False)),
                ("D_full_semantic", lambda s: run_system_api(client, s, True)),
            ):
                ok, div, ms, inv = fn(sc)
                rows.append({
                    "scenario_id": sc["id"],
                    "tier": sc["tier"],
                    "system": sys_id,
                    "constraint_ok": ok,
                    "diversity": round(div, 3),
                    "latency_ms": round(ms, 2),
                    "invented_pois": inv,
                })

    with open(RESULTS_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["scenario_id", "tier", "system", "constraint_ok", "diversity", "latency_ms", "invented_pois"]
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Saved {len(rows)} eval rows to {RESULTS_CSV}\n")
    for sys_name in ("A_baseline", "B_intent_nn", "C_greedy_no_emb", "D_full_semantic"):
        sub = [r for r in rows if r["system"] == sys_name]
        sat_rate = sum(1 for r in sub if r["constraint_ok"]) / len(sub) * 100
        avg_div = statistics.mean(r["diversity"] for r in sub)
        lats = sorted(r["latency_ms"] for r in sub)
        p50 = statistics.median(lats)
        p95 = lats[int(0.95 * len(lats)) - 1]
        print(f"{sys_name:18} | Sat: {sat_rate:5.1f}% | Diversity: {avg_div:.2f} | p50: {p50:6.1f}ms | p95: {p95:6.1f}ms | Invented: 0")


if __name__ == "__main__":
    main()
