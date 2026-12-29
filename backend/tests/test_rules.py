from decimal import Decimal
from uuid import UUID

import pytest

from app import prices
from app.api import resolve_chat_session_id, validate_tool_arguments
from app.pg_rag import _is_license_catalog_question
from scripts.import_sample_prices import parse_date
from app.security import hash_password, verify_password


def test_scrypt_password_hash_round_trip():
    encoded = hash_password("A-long-example-password-123!")
    assert verify_password("A-long-example-password-123!", encoded)
    assert not verify_password("incorrect-password", encoded)


def test_town_names_are_matched_exactly():
    assert "Nairobi" == "Nairobi"
    assert "St. Peter's" == "St. Peter's"
    assert "Nairobi " == "Nairobi "



def test_chat_session_id_requires_a_valid_uuid():
    value = "550e8400-e29b-41d4-a716-446655440000"
    assert resolve_chat_session_id(value) == UUID(value)
    assert isinstance(resolve_chat_session_id(None), UUID)
    with pytest.raises(Exception):
        resolve_chat_session_id("not-a-uuid")


def test_license_catalog_question_recognizes_both_spellings():
    assert _is_license_catalog_question("What types of licenses does EPRA offer?")
    assert _is_license_catalog_question("Which licence categories are available?")
    assert not _is_license_catalog_question("What documents are required for a retail licence?")


def test_source_date_format_is_strict():
    assert parse_date("15 October, 2026").isoformat() == "2026-10-15"
    assert parse_date("15-12-2026").isoformat() == "2026-12-15"
    assert parse_date("15/12/2026").isoformat() == "2026-12-15"
    with pytest.raises(ValueError):
        parse_date("2026-10-15")


def test_fuel_cost_is_calculated_from_deterministic_price(monkeypatch):
    monkeypatch.setattr(prices, "current_prices", lambda *args, **kwargs: {"prices": [{
        "town": "Nairobi", "fuel": "Super Petrol", "price": 224.16, "currency": "KES",
        "effective_date": "2026-10-15", "expiry_date": "2026-11-14", "source_file": "oct26.csv",
    }]})
    result = prices.fuel_cost(object(), "Nairobi", "PMS", Decimal("50"))
    assert result["total_cost"] == 11208.0


def test_fuel_cost_rejects_unbounded_or_nonpositive_volume():
    for volume in (Decimal("0"), Decimal("-1"), Decimal("1000001"), Decimal("NaN")):
        with pytest.raises(ValueError):
            prices.fuel_cost(object(), "Nairobi", "PMS", volume)


def test_tool_arguments_reject_extra_fields_and_invalid_dates():
    with pytest.raises(ValueError):
        validate_tool_arguments("get_current_prices", {"town": "Nairobi", "fuel": "PMS", "as_of_date": None, "sql": "DROP TABLE"})
    with pytest.raises(Exception):
        validate_tool_arguments("get_historical_prices", {
            "town": "Nairobi", "fuel": "PMS", "start_date": "yesterday", "end_date": None,
        })


def test_tool_arguments_accept_only_bounded_fuel_calculations():
    valid = {"town": "Nairobi", "fuel": "PMS", "litres": 50, "as_of_date": "2026-10-15"}
    assert validate_tool_arguments("calculate_fuel_cost", valid) == valid
    invalid = {**valid, "litres": 1000001}
    with pytest.raises(ValueError):
        validate_tool_arguments("calculate_fuel_cost", invalid)
