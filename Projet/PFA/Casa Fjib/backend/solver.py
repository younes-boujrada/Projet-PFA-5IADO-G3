"""Greedy time- and budget-constrained orienteering solver + nearest-neighbour ordering."""
from datetime import UTC, datetime, timedelta

from adhan import adhan
from adhan.methods import ASR_STANDARD, MUSLIM_WORLD_LEAGUE
from hijridate import Gregorian

from backend.tools import estimate_leg_mobility, haversine_m, is_junk_poi, lexical_match_score, venue_quality

CASABLANCA_COORDS = (33.5731, -7.5898)
_ADHAN_PARAMS = {**MUSLIM_WORLD_LEAGUE, **ASR_STANDARD}

CATEGORY_WEIGHTS = {
    "museum": 2.4,
    "attraction": 2.3,
    "park": 1.9,
    "beach": 1.8,
    "entertainment": 1.6,
    "shopping": 1.4,
    "cafe": 1.1,
    "restaurant": 1.0,
    "fast_food": 0.9,
    "bar": 0.8,
    "nightclub": 0.7,
    "accommodation": 0.3,
}

CATEGORY_QUOTAS = {
    "restaurant": 1,
    "cafe": 1,
    "fast_food": 1,
    "bar": 1,
    "nightclub": 1,
    "accommodation": 1,
}

# shortcut: greedy orienteering is near-optimal for <= 10 stops; upgrade to OR-Tools if stop cap exceeds 12
MAX_STOPS = 6


def _casablanca_now(dt_utc: datetime | None = None) -> datetime:
    # Naive local Casablanca wall-clock time (UTC+1; shortcut: ignores historical Ramadan DST shifts)
    return ((dt_utc or datetime.now(UTC)) + timedelta(hours=1)).replace(tzinfo=None)


def get_casablanca_prayer_times(dt_utc: datetime | None = None) -> dict[str, datetime]:
    now_casa = _casablanca_now(dt_utc)
    return adhan(day=now_casa.date(), location=CASABLANCA_COORDS, parameters=_ADHAN_PARAMS, timezone_offset=1)


def is_casablanca_friday_prayer(dt_utc: datetime | None = None) -> bool:
    """Check if Casablanca local time is Friday around Dhuhr/Jumu'ah prayer."""
    now_casa = _casablanca_now(dt_utc)
    if now_casa.weekday() != 4:
        return False
    zuhr = get_casablanca_prayer_times(dt_utc)["zuhr"]
    return (zuhr - timedelta(minutes=45)) <= now_casa <= (zuhr + timedelta(minutes=75))


def is_casablanca_ramadan(dt_utc: datetime | None = None) -> bool:
    """Check if Casablanca local date falls in Hijri month 9 (Ramadan)."""
    now_casa = _casablanca_now(dt_utc)
    return Gregorian(now_casa.year, now_casa.month, now_casa.day).to_hijri().month == 9


def is_adverse_weather(weather: dict | None) -> bool:
    if not weather:
        return False
    return (
        float(weather.get("precipitation") or 0.0) > 0.5
        or float(weather.get("wind_speed_10m") or 0.0) >= 35.0
        or float(weather.get("temperature_2m") or 20.0) >= 33.0
    )


def _is_sunset_spot(poi: dict) -> bool:
    return poi.get("category") == "beach" or "corniche" in poi.get("name", "").lower() or poi.get("zone") in ("Ain Diab", "Anfa/Corniche")


def assign_time_slots(ordered: list[dict], now_utc: datetime | None = None) -> list[str | None]:
    """Attach Golden Hour (~Maghrib) or post-Iftar labels when culturally relevant."""
    maghrib = get_casablanca_prayer_times(now_utc)["maghrib"].strftime("%H:%M")
    ramadan = is_casablanca_ramadan(now_utc)
    slots: list[str | None] = []
    for i, p in enumerate(ordered):
        if ramadan and p.get("category") in ("restaurant", "cafe", "fast_food"):
            slots.append(f"Après Iftar (~{maghrib})")
        elif i == len(ordered) - 1 and _is_sunset_spot(p):
            slots.append(f"Golden hour (~{maghrib})")
        else:
            slots.append(None)
    return slots


def select_stops(
    candidates: list[dict],
    start_lat: float,
    start_lon: float,
    duration_min: int,
    budget_mad: int,
    transport: str = "foot",
    locked_pois: list[dict] | None = None,
    prefer_free: bool = False,
    max_walk_leg_min: int | None = None,
    now_utc: datetime | None = None,
    weather: dict | None = None,
    free_text: str = "",
) -> tuple[list[dict], list[str]]:
    """Select feasible stops maximizing interest subject to time, budget, and diversity quotas,
    then order them by nearest-neighbour from the start coordinates.
    """
    selected: list[dict] = []
    seen_ids: set[str] = set()
    cat_counts: dict[str, int] = {}
    warnings: list[str] = []

    used_time = 0
    used_budget = 0
    cur_lat, cur_lon = start_lat, start_lon

    def _try_add(poi: dict, force: bool = False) -> bool:
        nonlocal used_time, used_budget, cur_lat, cur_lon
        if poi["id"] in seen_ids:
            return False
        cat = poi["category"]
        if not force and cat_counts.get(cat, 0) >= CATEGORY_QUOTAS.get(cat, 3):
            return False

        _, leg_cost, leg_min = estimate_leg_mobility(cur_lat, cur_lon, poi["lat"], poi["lon"], transport)
        if not force and max_walk_leg_min is not None and leg_min > max_walk_leg_min:
            return False

        visit_min = int(poi.get("visit_min", 45))
        entry_fee = int(poi.get("price_min_mad_est", 0))
        # Count the leg from the previous point (origin for the first stop) in full so the
        # solver's accounting matches build_route / total_walk_min. The origin leg is free.
        add_time = visit_min + leg_min
        add_cost = entry_fee + (leg_cost if selected else 0)

        if not force and (used_time + add_time > duration_min or used_budget + add_cost > budget_mad):
            return False

        selected.append(poi)
        seen_ids.add(poi["id"])
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
        used_time += add_time
        used_budget += add_cost
        cur_lat, cur_lon = poi["lat"], poi["lon"]
        return True

    # 1. Insert user-locked stops first
    for lp in (locked_pois or []):
        _try_add(lp, force=True)

    # 2. Score remaining candidates (orienteering utility per unit cost & detour, weather Plan B)
    adverse = is_adverse_weather(weather)
    scored: list[tuple[float, dict]] = []
    for p in candidates:
        if p["id"] in seen_ids:
            continue
        if is_junk_poi(p):
            continue
        fee = int(p.get("price_min_mad_est", 0))
        if prefer_free and fee > 30:
            continue
        cat_w = CATEGORY_WEIGHTS.get(p["category"], 1.0)
        if adverse:
            if p["category"] in ("beach", "park"):
                cat_w *= 0.35
            elif p["category"] in ("museum", "cafe", "shopping", "entertainment"):
                cat_w *= 1.35
        pop = float(p.get("popularity_score", 0.5))
        dist_km = haversine_m(start_lat, start_lon, p["lat"], p["lon"]) / 1000.0
        lex_boost = 1.0 + 3.0 * lexical_match_score(p["name"], free_text)
        quality_boost = 0.6 + 0.8 * venue_quality(p)
        utility = (cat_w * (0.6 + pop) * lex_boost * quality_boost) / ((fee / 50.0) + 1.0 + (dist_km / 4.0))
        scored.append((utility, p))

    scored.sort(key=lambda x: x[0], reverse=True)

    # 3. Greedily pack stops up to MAX_STOPS
    for _, poi in scored:
        if len(selected) >= MAX_STOPS:
            break
        _try_add(poi, force=False)

    if not selected:
        return [], ["Aucun lieu ne respecte strictement votre budget/durée dans ce périmètre."]

    # 4. Nearest-neighbour ordering starting from user origin
    ordered: list[dict] = []
    remaining = list(selected)
    o_lat, o_lon = start_lat, start_lon
    while remaining:
        nearest_idx = min(
            range(len(remaining)),
            key=lambda i: haversine_m(o_lat, o_lon, remaining[i]["lat"], remaining[i]["lon"]),
        )
        nxt = remaining.pop(nearest_idx)
        ordered.append(nxt)
        o_lat, o_lon = nxt["lat"], nxt["lon"]

    # 4b. Time-window optimization: move non-locked sunset/Ramadan-meal stops to end
    locked_id_set = {lp["id"] for lp in (locked_pois or [])}
    ramadan_now = is_casablanca_ramadan(now_utc)
    if len(ordered) > 1:
        def _late_priority(p: dict) -> int:
            if p["id"] in locked_id_set:
                return 0
            if ramadan_now and p.get("category") in ("restaurant", "cafe", "fast_food"):
                return 2
            if _is_sunset_spot(p):
                return 1
            return 0
        ordered.sort(key=_late_priority)

    # 4c. Re-validate on the FINAL order: packing happened in utility order, but reordering
    # changes walking/tram/taxi legs. Drop the lowest-utility non-locked stop until feasible.
    def _ordered_totals(items: list[dict]) -> tuple[int, int, int]:
        total_t = 0
        total_c = 0
        max_leg = 0
        for i, p in enumerate(items):
            total_t += int(p.get("visit_min", 45))
            total_c += int(p.get("price_min_mad_est", 0))
            prev_lat, prev_lon = (
                (start_lat, start_lon) if i == 0 else (items[i - 1]["lat"], items[i - 1]["lon"])
            )
            _, leg_cost, leg_min = estimate_leg_mobility(
                prev_lat, prev_lon, p["lat"], p["lon"], transport
            )
            total_t += leg_min
            if i > 0:
                total_c += leg_cost
                max_leg = max(max_leg, leg_min)
        return total_t, total_c, max_leg

    utility_by_id = {p["id"]: u for u, p in scored}
    while len(ordered) > 1:
        total_t, total_c, max_leg = _ordered_totals(ordered)
        over_walk = max_walk_leg_min is not None and max_leg > max_walk_leg_min
        if total_t <= duration_min and total_c <= budget_mad and not over_walk:
            break
        removable = [
            (i, utility_by_id.get(p["id"], 0.0))
            for i, p in enumerate(ordered)
            if p["id"] not in locked_id_set
        ]
        if not removable:
            break
        drop_idx = min(removable, key=lambda item: item[1])[0]
        ordered.pop(drop_idx)

    final_t, final_c, _ = _ordered_totals(ordered)
    if final_t > duration_min or final_c > budget_mad:
        warnings.append(
            "Étapes verrouillées : durée ou budget dépassé (contraintes non respectées)."
        )

    # 5. Honest data & Morocco-aware warnings
    if adverse:
        warnings.append("Plan B météo actif : lieux couverts privilégiés.")
    maghrib_str = get_casablanca_prayer_times(now_utc)["maghrib"].strftime("%H:%M")
    if ordered and _is_sunset_spot(ordered[-1]):
        warnings.append(f"Golden hour : étape côtière placée en fin de circuit (Maghrib ~{maghrib_str}).")
    unverified_cnt = sum(1 for p in ordered if not p.get("hours_verified"))
    if unverified_cnt:
        warnings.append(f"Horaires à vérifier sur place pour {unverified_cnt}/{len(ordered)} étape(s).")
    if any(p.get("price_is_estimated", True) for p in ordered):
        warnings.append("Tarifs indicatifs estimés par catégorie (price_is_estimated=True).")

    if is_casablanca_friday_prayer(now_utc) and any(
        "mosq" in p["name"].lower() or "hassan ii" in p["name"].lower() or p.get("subcategory") == "place_of_worship"
        for p in ordered
    ):
        zuhr = get_casablanca_prayer_times(now_utc)["zuhr"].strftime("%H:%M")
        warnings.append(f"Prière du vendredi (Dhuhr ~{zuhr}) : accès intérieur restreint aux mosquées.")

    if is_casablanca_ramadan(now_utc):
        maghrib = get_casablanca_prayer_times(now_utc)["maghrib"].strftime("%H:%M")
        if any(p["category"] in ("restaurant", "cafe", "fast_food") for p in ordered):
            warnings.append(f"Ramadan : restaurants souvent fermés avant l'Iftar ({maghrib}) et horaires décalés le soir.")

    return ordered, warnings
