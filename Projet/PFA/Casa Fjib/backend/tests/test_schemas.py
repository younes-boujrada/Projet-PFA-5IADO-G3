"""Schema boundary tests (valid & invalid inputs)."""
import pytest
from pydantic import ValidationError

from backend.schemas import FeedbackRequest, ItineraryRequest


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"lat": 33.45, "lon": -7.75, "duration_min": 30, "budget_mad": 0},
        {"lat": 33.68, "lon": -7.45, "duration_min": 480, "budget_mad": 5000},
        {"transport": "tram", "language": "darija", "halal_mode": True},
        {"sections": ["restaurants", "museums"], "meal_time": "breakfast_brunch"},
        {"traveller_mode": "family", "free_text": "3h a pied Habous"},
        {"traveller_mode": "student", "locked_poi_ids": ["casa_00001", "casa_00004"]},
    ],
)
def test_itinerary_request_valid(kwargs):
    req = ItineraryRequest(**kwargs)
    assert 33.45 <= req.lat <= 33.68


@pytest.mark.parametrize(
    "kwargs",
    [
        {"lat": 31.62, "lon": -7.98},  # Marrakech out of bbox
        {"lat": 33.90, "lon": -7.61},
        {"lon": -8.10},
        {"duration_min": 10},
        {"duration_min": 900},
        {"budget_mad": -10},
        {"budget_mad": 10000},
        {"transport": "helicopter"},
        {"language": "jp"},
        {"free_text": "x" * 401},
    ],
)
def test_itinerary_request_invalid(kwargs):
    with pytest.raises(ValidationError):
        ItineraryRequest(**kwargs)


def test_feedback_request_validation():
    fb = FeedbackRequest(poi_id="casa_00001", field="opening_hours", correction="Open 09:00-18:00")
    assert fb.poi_id == "casa_00001"
    with pytest.raises(ValidationError):
        FeedbackRequest(poi_id="x", field="invalid_field", correction="a")
