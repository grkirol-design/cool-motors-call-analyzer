from services.analysis_service import load_mock_analysis
from services.storage_service import get_all_analyses, init_db, save_analysis


def test_storage_creates_db(monkeypatch, tmp_path):
    db_path = tmp_path / "calls.db"
    uploads_dir = tmp_path / "uploads"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("UPLOADS_DIR", str(uploads_dir))

    ok, message = init_db()

    assert ok, message
    assert db_path.exists()


def test_storage_saves_and_reads_one_record(monkeypatch, tmp_path):
    db_path = tmp_path / "calls.db"
    uploads_dir = tmp_path / "uploads"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("UPLOADS_DIR", str(uploads_dir))

    analysis = load_mock_analysis()
    ok, message, record_id = save_analysis("demo_call", "текст демо-звонка", analysis)
    records = get_all_analyses()

    assert ok, message
    assert record_id is not None
    assert len(records) == 1
    assert records[0]["source_type"] == "demo_call"
    assert records[0]["is_mock"] is True
