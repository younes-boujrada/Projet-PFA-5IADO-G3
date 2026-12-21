"""Unit tests for spatial search radius handling, query cache and route origin handling."""
import asyncio

import numpy as np
from scipy.spatial import cKDTree

import backend.tools as tools
from backend.tools import build_route, haversine_m, is_junk_poi, search_pois, venue_quality


def _poi(pid, lat, lon, cat="museum"):
    return {
        "id": pid,
        "name": f"Place {pid}",
        "category": cat,
        "zone": "Maarif",
        "lat": lat,
        "lon": lon,
        "popularity_score": 0.5,
        "price_min_mad_est": 0,
        "price_max_mad_est": 0,
        "visit_min": 30,
        "sources": "osm",
    }


def _tree(pois):
    return cKDTree([(p["lat"], p["lon"]) for p in pois])


def test_search_respects_exact_haversine_radius_when_dense():
    # 30 POIs clustered within ~200 m of the origin so the sparse-area expansion does NOT trigger.
    center_lat, center_lon = 33.588, -7.611
    dense = [_poi(f"near{i}", center_lat + i * 0.00003, center_lon + i * 0.00002) for i in range(30)]
    # ~1.7 km away: inside the old buggy 2.5*radius filter, outside the requested 1 km radius.
    far = _poi("far", center_lat + 0.015, center_lon)
    assert haversine_m(center_lat, center_lon, far["lat"], far["lon"]) > 1000
    pois = dense + [far]
    result = search_pois(pois, _tree(pois), center_lat, center_lon, radius_km=1.0, top_k=100)
    ids = {p["id"] for p in result}
    assert "far" not in ids
    assert {p["id"] for p in dense} <= ids
    assert all(haversine_m(center_lat, center_lon, p["lat"], p["lon"]) <= 1000 for p in result)


def test_search_expands_radius_in_sparse_area_consistently():
    center_lat, center_lon = 33.588, -7.611
    # Only two POIs nearby -> sparse expansion to 2.5 x radius (2.5 km) applies.
    near = _poi("near", center_lat + 0.001, center_lon)
    mid = _poi("mid", center_lat + 0.018, center_lon)  # ~2.0 km: within expansion
    outside = _poi("outside", center_lat + 0.035, center_lon)  # ~3.9 km: outside expansion
    pois = [near, mid, outside]
    result = search_pois(pois, _tree(pois), center_lat, center_lon, radius_km=1.0, top_k=100)
    ids = {p["id"] for p in result}
    assert "near" in ids and "mid" in ids
    assert "outside" not in ids


def test_build_route_with_origin_counts_first_leg():
    stops = [
        _poi("a", 33.598, -7.611),
        _poi("b", 33.590, -7.620),
    ]
    origin = (33.588, -7.611)
    coords, dists, mins, used_fallback = asyncio.run(build_route(stops, "foot", origin=origin))
    assert used_fallback is True
    assert len(dists) == len(mins) == len(stops) == 2
    assert mins[0] >= 1 and dists[0] > 0
    assert coords[0] == [origin[0], origin[1]]
    assert coords[-1] == [stops[-1]["lat"], stops[-1]["lon"]]

    # Without origin the legacy convention is preserved (leg 0 == 0).
    _, dists0, mins0, _ = asyncio.run(build_route(stops, "foot"))
    assert dists0[0] == 0 and mins0[0] == 0 and mins0[1] >= 1


def test_build_route_single_stop_with_origin_has_origin_leg():
    stops = [_poi("a", 33.598, -7.611)]
    _, dists, mins, _ = asyncio.run(build_route(stops, "foot", origin=(33.588, -7.611)))
    assert len(dists) == 1 and dists[0] > 0 and mins[0] >= 1


def test_search_and_quality_exclude_non_visitable_entries():
    # OSM-derived catalog contains listings / shops mislabelled as leisure categories.
    center = (33.588, -7.611)
    real = dict(
        _poi("real", center[0], center[1]),
        name="Villa des Arts", subcategory="art_museum", website="https://example.org", phone="+212",
    )
    listing = dict(_poi("listing", center[0], center[1]), name="Location appartement meuble et bien situe", category="attraction")
    hardware = dict(_poi("diy", center[0], center[1]), name="Didali", category="park", subcategory="hardware_store", website="https://x.org", phone="+212")
    street = dict(_poi("street", center[0], center[1]), name="93 Avenue Mers Sultan", category="attraction")
    pois = [real, listing, hardware, street]
    result = search_pois(pois, _tree(pois), center[0], center[1], radius_km=1.0, top_k=10)
    assert [p["id"] for p in result] == ["real"]
    assert is_junk_poi(listing) and is_junk_poi(hardware) and is_junk_poi(street)
    assert not is_junk_poi(real)
    assert venue_quality(real) > venue_quality(_poi("plain", center[0], center[1]))
    assert venue_quality(listing) == 0.0


def test_encode_query_is_cached(monkeypatch):
    class FakeEncoder:
        calls = 0

        def encode(self, texts, normalize_embeddings=True, **kwargs):
            FakeEncoder.calls += 1
            return np.ones((1, 4), dtype=np.float32) / 2.0

    tools._QUERY_VEC_CACHE.clear()
    enc = FakeEncoder()
    v1 = tools._encode_query(enc, "musee art deco")
    v2 = tools._encode_query(enc, "musee art deco")
    assert FakeEncoder.calls == 1
    assert np.array_equal(v1, v2)
