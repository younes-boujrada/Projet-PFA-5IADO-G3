"""Calendar, grounding and conversation regression checks without model downloads."""
from datetime import date
from types import SimpleNamespace

import pytest

from backend.assistant import Criteria, Question, criteria_for, eligible, event_card, period

TODAY = date(2026, 12, 10)


def test_casablanca_weekend_and_sunday_overlap():
    assert period("this weekend", TODAY) == (date(2026, 12, 12), date(2026, 12, 13))
    sunday = date(2026, 12, 13)
    assert period("this weekend", sunday) == (sunday, sunday)
    assert period("concerts on march 26, 2027", TODAY) == (date(2027, 3, 26),) * 2


def test_followup_keeps_topic_and_replaces_area():
    c = Criteria(topic="brunch", area="Maarif", lowest=15)
    next_c, _ = criteria_for(Question(message="What about near Oulfa?", context=c), ["Maarif"], TODAY)
    assert (next_c.topic, next_c.area) == ("brunch", "Oulfa")
    cheap, _ = criteria_for(Question(message="Something cheaper", context=next_c), [], TODAY)
    assert cheap.cheaper_than == 15 and cheap.area == "Oulfa"
    reset, _ = criteria_for(Question(message="concerts this weekend", context=cheap), [], TODAY)
    assert reset.area == "" and reset.cheaper_than is None


def test_event_budget_date_and_type_are_exact():
    c = Criteria(kind="event", budget=100, start=TODAY, end=TODAY)
    item = dict(title="Fixture", date="2026-12-09", end_date="2026-12-11",
                location="Casablanca", category="concert", url="https://example.org")
    def fits(**changes):
        return eligible(event_card({**item, **changes}), c, SimpleNamespace(), TODAY, False, "concert", [])
    assert fits(price_mad=100)
    assert not fits()
    assert not fits(price_mad=101)
    assert not fits(price_mad=0, end_date="2026-12-09")
    assert not fits(price_mad=0, category="expo")


def test_period_supports_french_arabic_and_rejects_invalid_dates():
    assert period("concerts on march 26, 2027", TODAY) == (date(2027, 3, 26),) * 2
    # French month names used to crash strptime with ValueError -> HTTP 500.
    assert period("concert 26 mars 2027", TODAY) == (date(2027, 3, 26),) * 2
    assert period("festival 14 fevrier 2027", TODAY) == (date(2027, 2, 14),) * 2
    assert period("expo 5 aout 2027", TODAY) == (date(2027, 8, 5),) * 2
    assert period("حفل 26 مارس 2027", TODAY) == (date(2027, 3, 26),) * 2
    assert period("concert 2027-03-26", TODAY) == (date(2027, 3, 26),) * 2
    # Month + year still yields the whole month.
    assert period("festival mars 2027", TODAY) == (date(2027, 3, 1), date(2027, 3, 31))
    # Invalid explicit dates raise ValueError so /api/assistant can answer 422.
    with pytest.raises(ValueError):
        period("concert 31 fevrier 2027", TODAY)
    with pytest.raises(ValueError):
        period("concert 2027-02-31", TODAY)
    # Unknown words are not treated as dates.
    assert period("best cafe in casablanca", TODAY) == (None, None)

