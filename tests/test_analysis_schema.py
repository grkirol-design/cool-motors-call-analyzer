from services.analysis_service import validate_analysis_schema


def test_validate_analysis_schema_fills_missing_fields():
    result = validate_analysis_schema({})

    assert result["summary"]
    assert result["client_interest"] == []
    assert result["budget"]["text"] == "бюджет не назван"
    assert result["evidence"] == []


def test_confidence_score_is_clamped_to_zero_one():
    high = validate_analysis_schema({"confidence_score": 3})
    low = validate_analysis_schema({"confidence_score": -2})

    assert high["confidence_score"] == 1.0
    assert low["confidence_score"] == 0.0


def test_invalid_urgency_is_replaced():
    result = validate_analysis_schema({"urgency": "сверхсрочно"})

    assert result["urgency"] == "не определено"
