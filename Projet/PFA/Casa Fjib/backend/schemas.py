"""Pydantic v2 API contracts and internal intent schemas for Casa Fjib."""
from typing import Literal

from pydantic import BaseModel, Field

ALLOWED_CATEGORIES = (
    "restaurant",
    "cafe",
    "fast_food",
    "bar",
    "nightclub",
    "museum",
    "attraction",
    "accommodation",
    "park",
    "beach",
    "shopping",
    "entertainment",
)

SectionType = Literal["restaurants", "events", "activities", "things_to_do", "museums"]
TransportType = Literal["foot", "tram", "taxi", "car"]
LanguageType = Literal["fr", "ar", "en", "darija"]
TravellerModeType = Literal["default", "family", "student", "accessibility", "solo_night"]
MealTimeType = Literal["breakfast_brunch", "lunch_dinner"]


class ItineraryRequest(BaseModel):
    lat: float = Field(33.5883, ge=33.45, le=33.68)
    lon: float = Field(-7.6114, ge=-7.75, le=-7.45)
    duration_min: int = Field(180, ge=30, le=480)
    budget_mad: int = Field(150, ge=0, le=5000)
    transport: TransportType = "foot"
    language: LanguageType = "fr"
    free_text: str = Field("", max_length=400)
    sections: list[SectionType] = Field(default_factory=list)
    meal_time: MealTimeType | None = None
    halal_mode: bool = False
    traveller_mode: TravellerModeType = "default"
    zone: str | None = None
    locked_poi_ids: list[str] = Field(default_factory=list, max_length=12)
    exclude_poi_ids: list[str] = Field(default_factory=list, max_length=20)
    days: int = Field(1, ge=1, le=3)
    refinement_text: str = Field("", max_length=250)


class IntentSchema(BaseModel):
    categories: list[str] = Field(default_factory=list)
    budget_mad: int | None = Field(None, ge=0, le=5000)
    duration_min: int | None = Field(None, ge=30, le=480)
    preferred_zones: list[str] = Field(default_factory=list)
    exclude_alcohol: bool = False
    meal_time: MealTimeType | None = None
    language_detected: LanguageType = "fr"
    out_of_scope: bool = False


class POISummary(BaseModel):
    id: str
    name: str
    name_ar: str | None = None
    category: str
    subcategory: str | None = None
    section: str | None = None
    zone: str
    lat: float
    lon: float
    address: str | None = None
    phone: str | None = None
    website: str | None = None
    opening_hours: str | None = None
    hours_verified: bool = False
    price_min_mad_est: int = 0
    price_max_mad_est: int = 0
    price_is_estimated: bool = True
    popularity_score: float = 0.5
    meal_tags: list[str] = Field(default_factory=list)
    sources: str = "osm"


class POIStop(BaseModel):
    poi_id: str
    name: str
    name_ar: str | None = None
    category: str
    section: str | None = None
    zone: str
    lat: float
    lon: float
    address: str | None = None
    visit_min: int
    entry_fee_mad: int
    price_min_mad_est: int
    price_max_mad_est: int
    price_is_estimated: bool
    walk_from_prev_min: int = 0
    walk_from_prev_m: int = 0
    leg_transport: str = "foot"
    leg_cost_mad: int = 0
    source_confidence: str
    hours_verified: bool
    opening_hours: str | None = None
    why_this_stop: str
    local_tip: str | None = None
    weather_warning: str | None = None
    audio_story: str | None = None
    planned_time_slot: str | None = None
    day: int = 1


class ItineraryResponse(BaseModel):
    itinerary_id: str
    stops: list[POIStop]
    total_visit_min: int
    total_walk_min: int
    total_cost_mad: int
    polyline: str
    polyline_coords: list[list[float]]
    warnings: list[str] = Field(default_factory=list)
    constraint_satisfied: bool
    latency_ms: int
    llm_provider: str
    cache_hit: bool


class ErrorResponse(BaseModel):
    code: Literal["OUT_OF_SCOPE", "NO_RESULTS", "TIMEOUT", "VALIDATION", "RATE_LIMIT", "INTERNAL"]
    message: str
    suggestion: str | None = None


class FeedbackRequest(BaseModel):
    poi_id: str = Field(..., min_length=3, max_length=40)
    field: Literal["opening_hours", "price", "location", "closed", "other"]
    correction: str = Field(..., min_length=2, max_length=250)
    language: LanguageType = "fr"


class DirectRouteRequest(BaseModel):
    start_lat: float = Field(..., ge=33.40, le=33.75)
    start_lon: float = Field(..., ge=-7.85, le=-7.35)
    dest_lat: float = Field(..., ge=33.40, le=33.75)
    dest_lon: float = Field(..., ge=-7.85, le=-7.35)
    dest_id: str | None = Field(default=None, max_length=64)
    dest_name: str = Field(default="Destination", min_length=1, max_length=160)
    dest_zone: str = Field(default="Casablanca", max_length=80)
    dest_category: str = Field(default="attraction", max_length=60)
    transport: Literal["foot", "tram", "taxi"] = "foot"
    language: LanguageType = "fr"
