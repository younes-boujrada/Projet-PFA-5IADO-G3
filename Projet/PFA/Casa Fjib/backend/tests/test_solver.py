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
