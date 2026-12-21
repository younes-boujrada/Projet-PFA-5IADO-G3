"""Unit tests for the greedy orienteering solver & mobility estimator."""
from datetime import UTC, datetime

from backend.solver import assign_time_slots, is_casablanca_friday_prayer, is_casablanca_ramadan, select_stops
from backend.tools import estimate_leg_mobility, parse_rss_events, weather_warning_for_poi


def _make_poi(pid, cat, lat, lon, fee=0, visit=45, pop=0.7, hrs=None, name="Place"):
    return {
        "id": pid,
        "name": name,
        "category": cat,
        "zone": "Maarif",
        "lat": lat,
        "lon": lon,
        "price_min_mad_est": fee,
        "price_max_mad_est": fee + 20,
        "price_is_estimated": True,
        "visit_min": visit,
        "popularity_score": pop,
        "hours_verified": bool(hrs),
        "opening_hours": hrs,
        "sources": "osm",
    }


def test_respects_budget_and_duration():
    candidates = [
        _make_poi("p1", "museum", 33.588, -7.612, fee=50, visit=60),
        _make_poi("p2", "park", 33.589, -7.613, fee=0, visit=40),
        _make_poi("p3", "cafe", 33.590, -7.614, fee=20, visit=30),
        _make_poi("p4", "restaurant", 33.591, -7.615, fee=200, visit=60),  # over 100 MAD budget
    ]
    stops, warnings = select_stops(candidates, 33.588, -7.611, duration_min=180, budget_mad=100)
    ids = [s["id"] for s in stops]
    assert "p4" not in ids
    assert sum(s["price_min_mad_est"] for s in stops) <= 100
    assert sum(s["visit_min"] for s in stops) <= 180
    assert any("price_is_estimated" in w for w in warnings)


def test_enforces_restaurant_and_cafe_quotas():
    candidates = [
        _make_poi("c1", "cafe", 33.588, -7.612, fee=15, visit=30, pop=0.9),
        _make_poi("c2", "cafe", 33.589, -7.612, fee=15, visit=30, pop=0.8),
        _make_poi("r1", "restaurant", 33.588, -7.613, fee=60, visit=50, pop=0.9),
        _make_poi("r2", "restaurant", 33.589, -7.613, fee=60, visit=50, pop=0.8),
        _make_poi("m1", "museum", 33.590, -7.614, fee=20, visit=50, pop=0.8),
    ]
    stops, _ = select_stops(candidates, 33.588, -7.611, duration_min=300, budget_mad=500)
    cats = [s["category"] for s in stops]
    assert cats.count("cafe") <= 1
    assert cats.count("restaurant") <= 1
    assert "m1" in [s["id"] for s in stops]


def test_locked_stops_preserved():
    locked = [_make_poi("lock1", "attraction", 33.588, -7.612, fee=0, visit=45)]
    candidates = [_make_poi("p2", "park", 33.589, -7.613, fee=0, visit=40)]
    stops, _ = select_stops(candidates, 33.588, -7.611, duration_min=150, budget_mad=100, locked_pois=locked)
    assert stops[0]["id"] == "lock1" or any(s["id"] == "lock1" for s in stops)


def test_friday_prayer_helper():
    # Friday 2026-12-04 12:00 UTC -> 13:00 Casablanca (near Zuhr ~13:20)
    fri = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    sat = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
    assert is_casablanca_friday_prayer(fri) is True
    assert is_casablanca_friday_prayer(sat) is False


def test_ramadan_and_weather_warnings():
    # 2026-02-20 is in Ramadan 1447 AH (month 9)
    ramadan_dt = datetime(2026, 2, 20, 12, 0, tzinfo=UTC)
    non_ramadan_dt = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    assert is_casablanca_ramadan(ramadan_dt) is True
    assert is_casablanca_ramadan(non_ramadan_dt) is False

    candidates = [_make_poi("c1", "cafe", 33.588, -7.612, fee=20, visit=30)]
    _, warns = select_stops(candidates, 33.588, -7.611, 120, 100, now_utc=ramadan_dt)
    assert any("Ramadan" in w for w in warns)

    outdoor = _make_poi("b1", "beach", 33.59, -7.66)
    indoor = _make_poi("m1", "museum", 33.59, -7.62)
    rainy = {"precipitation": 2.4, "wind_speed_10m": 15.0, "temperature_2m": 18.0}
    assert "Pluie" in (weather_warning_for_poi(outdoor, rainy) or "")
    assert weather_warning_for_poi(indoor, rainy) is None


def test_plan_b_weather_golden_hour_transit_and_rss():
    beach = _make_poi("b1", "beach", 33.589, -7.660, fee=0, visit=40, pop=0.9, name="La Corniche")
    museum = _make_poi("m1", "museum", 33.588, -7.620, fee=0, visit=40, pop=0.8, name="Villa des Arts")
    rainy = {"precipitation": 3.0, "wind_speed_10m": 20.0, "temperature_2m": 19.0}

    stops, warns = select_stops([beach, museum], 33.588, -7.620, 60, 100, weather=rainy)
    assert stops[0]["id"] == "m1"
    assert any("Plan B" in w for w in warns)

    # Clear weather places beach at end for Golden hour
    ordered, _ = select_stops([beach, museum], 33.588, -7.620, 150, 100, weather={"precipitation": 0, "wind_speed_10m": 5, "temperature_2m": 22})
    slots = assign_time_slots(ordered)
    assert ordered[-1]["id"] == "b1" and slots[-1] and "Golden hour" in slots[-1]

    # Real OSM transit station names (Place Mohammed V -> Ain Diab)
    mode, cost, _ = estimate_leg_mobility(33.5883, -7.6114, 33.5850, -7.6750, "tram")
    assert "tram (" in mode and cost == 7

    xml = "<rss><channel><item><title>test</title></item><item><title>Festival Casa 2026</title><pubDate>Mon, 01 Jun 2026</pubDate><link>https://casaevents.ma/f</link></item></channel></rss>"
    parsed = parse_rss_events(xml, "casaevents.ma")
    assert parsed == []  # Publication alone does not establish a performance date.
    from datetime import date

    from backend.tools import upcoming_events
    dated = xml.replace("<pubDate>", '<ev:startdate xmlns:ev="http://purl.org/rss/1.0/modules/event/">2026-12-03</ev:startdate><pubDate>')
    event = parse_rss_events(dated, "casaevents.ma")[0]
    assert upcoming_events([event, event], date(2026, 12, 3)) == [event]
    assert upcoming_events([event], date(2026, 12, 4)) == []


def _ordered_totals(ordered, start_lat, start_lon, transport):
    total_t = 0
    total_c = 0
    for i, p in enumerate(ordered):
        total_t += int(p.get("visit_min", 45))
        total_c += int(p.get("price_min_mad_est", 0))
        prev_lat, prev_lon = (start_lat, start_lon) if i == 0 else (ordered[i - 1]["lat"], ordered[i - 1]["lon"])
        _, leg_cost, leg_min = estimate_leg_mobility(prev_lat, prev_lon, p["lat"], p["lon"], transport)
        total_t += leg_min
        if i > 0:
            total_c += leg_cost
    return total_t, total_c


def test_first_leg_from_origin_counts_toward_duration():
    # ~1.1 km away -> walk time estimated from the origin.
    far = _make_poi("far", "museum", 33.598, -7.612, fee=0, visit=45)
    leg_min = estimate_leg_mobility(33.588, -7.611, far["lat"], far["lon"], "foot")[2]
    assert leg_min > 5
    stops, _ = select_stops([far], 33.588, -7.611, duration_min=45 + leg_min, budget_mad=100)
    assert [s["id"] for s in stops] == ["far"]
    total_t, _ = _ordered_totals(stops, 33.588, -7.611, "foot")
    assert total_t == 45 + leg_min
    # One minute short: the origin leg makes the trip infeasible (used to be ignored).
    stops_short, warnings = select_stops([far], 33.588, -7.611, duration_min=44 + leg_min, budget_mad=100)
    assert stops_short == []
    assert warnings


def test_final_order_respects_budget_and_duration_after_reordering():
    # Taxi fares depend on distance; packing order differs from nearest-neighbour order.
    candidates = [
        _make_poi("a", "museum", 33.5885, -7.6120, fee=60, visit=40, pop=0.95),
        _make_poi("b", "park", 33.6000, -7.6300, fee=10, visit=40, pop=0.90),
        _make_poi("c", "attraction", 33.5800, -7.6000, fee=20, visit=30, pop=0.85),
        _make_poi("d", "cafe", 33.5920, -7.6200, fee=20, visit=25, pop=0.80),
        _make_poi("e", "shopping", 33.5850, -7.6050, fee=15, visit=25, pop=0.75),
    ]
    for transport in ("foot", "taxi", "tram"):
        for budget in (60, 90, 140):
            for duration in (90, 130, 180):
                stops, _ = select_stops(
                    candidates, 33.588, -7.611, duration_min=duration, budget_mad=budget, transport=transport
                )
                if not stops:
                    continue
                total_t, total_c = _ordered_totals(stops, 33.588, -7.611, transport)
                assert total_t <= duration, (transport, budget, duration, total_t)
                assert total_c <= budget, (transport, budget, duration, total_c)


def test_locked_stops_that_break_constraints_are_kept_and_flagged():
    locked = [_make_poi("lock1", "attraction", 33.588, -7.612, fee=500, visit=45)]
    candidates = [_make_poi("p1", "park", 33.589, -7.613, fee=0, visit=30)]
    stops, warns = select_stops(
        candidates, 33.588, -7.611, duration_min=90, budget_mad=50, locked_pois=locked
    )
    assert [s["id"] for s in stops] == ["lock1"]
    assert any("verrouill" in w.lower() for w in warns)


def test_solver_never_picks_non_visitable_listings():
    junk = _make_poi("junk", "attraction", 33.5885, -7.612, pop=0.95, name="Location appartement meuble Casablanca")
    store = _make_poi("store", "park", 33.5885, -7.612, pop=0.95, name="Didali")
    store["subcategory"] = "hardware_store"
    real = _make_poi("real", "museum", 33.589, -7.613, fee=0, visit=45, pop=0.6, name="Villa des Arts")
    stops, _ = select_stops([junk, store, real], 33.588, -7.611, duration_min=180, budget_mad=200)
    assert [s["id"] for s in stops] == ["real"]
