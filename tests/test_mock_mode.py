from services.analysis_service import analyze_call, load_mock_analysis


def test_demo_analysis_loads():
    analysis = load_mock_analysis()

    assert analysis["summary"]
    assert analysis["is_mock"] is True
    assert "crm_tags" in analysis


def test_mock_analysis_returns_mock_flag():
    analysis = analyze_call("короткий текст допустим для force_mock", force_mock=True)

    assert analysis["is_mock"] is True
    assert analysis["product_categories"]
