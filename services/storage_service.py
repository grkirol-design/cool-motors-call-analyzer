from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from services.analysis_service import PROJECT_ROOT, get_setting


JSON_FIELDS = {
    "client_interest",
    "mentioned_products",
    "product_categories",
    "use_case",
    "objections",
    "crm_tags",
    "missing_info",
    "evidence",
    "raw_json",
}


def _resolve_project_path(value: str) -> Path:
    return PROJECT_ROOT / value


def get_database_path() -> Path:
    return _resolve_project_path(str(get_setting("DATABASE_PATH", "data/calls.db")))


def get_uploads_dir() -> Path:
    return _resolve_project_path(str(get_setting("UPLOADS_DIR", "data/uploads")))


def ensure_data_dirs() -> tuple[bool, str]:
    try:
        get_database_path().parent.mkdir(parents=True, exist_ok=True)
        get_uploads_dir().mkdir(parents=True, exist_ok=True)
        return True, "Папки data/ и data/uploads/ готовы."
    except Exception as exc:
        return False, f"Не удалось подготовить папки данных: {exc}"


def _connect() -> sqlite3.Connection:
    ok, message = ensure_data_dirs()
    if not ok:
        raise RuntimeError(message)
    connection = sqlite3.connect(get_database_path())
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> tuple[bool, str]:
    try:
        with _connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS call_analyses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    external_call_id TEXT,
                    bitrix_call_id TEXT,
                    bitrix_activity_id TEXT,
                    call_datetime TEXT,
                    manager_name TEXT,
                    client_phone_masked TEXT,
                    call_duration INTEGER,
                    source_filename TEXT,
                    audio_file_path TEXT,
                    transcript TEXT,
                    processing_status TEXT,
                    error_message TEXT,
                    summary TEXT,
                    client_interest TEXT,
                    mentioned_products TEXT,
                    product_categories TEXT,
                    use_case TEXT,
                    budget_value REAL,
                    budget_currency TEXT,
                    budget_text TEXT,
                    budget_is_explicitly_mentioned INTEGER,
                    urgency TEXT,
                    purchase_intent TEXT,
                    objections TEXT,
                    next_step TEXT,
                    recommended_message TEXT,
                    follow_up_deadline TEXT,
                    crm_tags TEXT,
                    lead_quality TEXT,
                    risk_of_lost_lead TEXT,
                    missing_info TEXT,
                    manager_recommendation TEXT,
                    confidence_score REAL,
                    evidence TEXT,
                    raw_json TEXT,
                    is_mock INTEGER
                )
                """
            )
        return True, "SQLite-база готова."
    except Exception as exc:
        return False, f"Не удалось создать SQLite-базу: {exc}"


def serialize_json_field(value: Any) -> str:
    return json.dumps(value if value is not None else [], ensure_ascii=False)


def deserialize_json_field(value: Any) -> Any:
    if value in (None, ""):
        return []
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return value


def _list_to_text(value: Any) -> str:
    items = deserialize_json_field(value)
    if isinstance(items, list):
        return ", ".join(str(item) for item in items if item not in (None, ""))
    return str(items or "")


def save_analysis(
    source_type: str,
    transcript: str,
    analysis: dict[str, Any],
    *,
    source_filename: str | None = None,
    audio_file_path: str | None = None,
    processing_status: str = "saved",
    error_message: str | None = None,
    external_call_id: str | None = None,
) -> tuple[bool, str, int | None]:
    ok, message = init_db()
    if not ok:
        return False, message, None

    budget = analysis.get("budget", {}) if isinstance(analysis.get("budget"), dict) else {}
    raw_json = dict(analysis)

    row = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "source_type": source_type,
        "external_call_id": external_call_id,
        "bitrix_call_id": None,
        "bitrix_activity_id": None,
        "call_datetime": None,
        "manager_name": None,
        "client_phone_masked": None,
        "call_duration": None,
        "source_filename": source_filename,
        "audio_file_path": audio_file_path,
        "transcript": transcript,
        "processing_status": processing_status,
        "error_message": error_message,
        "summary": analysis.get("summary"),
        "client_interest": serialize_json_field(analysis.get("client_interest")),
        "mentioned_products": serialize_json_field(analysis.get("mentioned_products")),
        "product_categories": serialize_json_field(analysis.get("product_categories")),
        "use_case": serialize_json_field(analysis.get("use_case")),
        "budget_value": budget.get("value"),
        "budget_currency": budget.get("currency"),
        "budget_text": budget.get("text"),
        "budget_is_explicitly_mentioned": int(bool(budget.get("is_explicitly_mentioned"))),
        "urgency": analysis.get("urgency"),
        "purchase_intent": analysis.get("purchase_intent"),
        "objections": serialize_json_field(analysis.get("objections")),
        "next_step": analysis.get("next_step"),
        "recommended_message": analysis.get("recommended_message"),
        "follow_up_deadline": analysis.get("follow_up_deadline"),
        "crm_tags": serialize_json_field(analysis.get("crm_tags")),
        "lead_quality": analysis.get("lead_quality"),
        "risk_of_lost_lead": analysis.get("risk_of_lost_lead"),
        "missing_info": serialize_json_field(analysis.get("missing_info")),
        "manager_recommendation": analysis.get("manager_recommendation"),
        "confidence_score": analysis.get("confidence_score"),
        "evidence": serialize_json_field(analysis.get("evidence")),
        "raw_json": serialize_json_field(raw_json),
        "is_mock": int(bool(analysis.get("is_mock"))),
    }

    try:
        columns = ", ".join(row.keys())
        placeholders = ", ".join(["?"] * len(row))
        with _connect() as connection:
            cursor = connection.execute(
                f"INSERT INTO call_analyses ({columns}) VALUES ({placeholders})",
                list(row.values()),
            )
            record_id = int(cursor.lastrowid)
        return True, f"Анализ сохранён в историю, ID {record_id}.", record_id
    except Exception as exc:
        return False, f"Ошибка сохранения в SQLite: {exc}", None


def get_all_analyses() -> list[dict[str, Any]]:
    ok, _message = init_db()
    if not ok:
        return []
    try:
        with _connect() as connection:
            rows = connection.execute(
                "SELECT * FROM call_analyses ORDER BY datetime(created_at) DESC, id DESC"
            ).fetchall()
    except Exception:
        return []

    records = []
    for row in rows:
        record = dict(row)
        for field in JSON_FIELDS:
            if field in record:
                record[field] = deserialize_json_field(record[field])
        record["is_mock"] = bool(record.get("is_mock"))
        record["budget_is_explicitly_mentioned"] = bool(record.get("budget_is_explicitly_mentioned"))
        records.append(record)
    return records


def get_history_table_records() -> list[dict[str, Any]]:
    records = []
    for record in get_all_analyses():
        records.append(
            {
                "created_at": record.get("created_at"),
                "source_type": record.get("source_type"),
                "summary": record.get("summary"),
                "product_categories": _list_to_text(record.get("product_categories")),
                "budget_text": record.get("budget_text"),
                "urgency": record.get("urgency"),
                "purchase_intent": record.get("purchase_intent"),
                "lead_quality": record.get("lead_quality"),
                "risk_of_lost_lead": record.get("risk_of_lost_lead"),
                "next_step": record.get("next_step"),
                "crm_tags": _list_to_text(record.get("crm_tags")),
                "is_mock": record.get("is_mock"),
            }
        )
    return records


def clear_history() -> tuple[bool, str]:
    ok, message = init_db()
    if not ok:
        return False, message
    try:
        with _connect() as connection:
            connection.execute("DELETE FROM call_analyses")
        return True, "История очищена."
    except Exception as exc:
        return False, f"Не удалось очистить историю: {exc}"
