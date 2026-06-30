from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

try:
    import streamlit as st
except Exception:  # pragma: no cover - Streamlit is optional in unit tests.
    st = None

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover - dependency is declared, fallback is safe.
    load_dotenv = None


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROMPT_PATH = PROJECT_ROOT / "prompts" / "call_analysis_prompt.txt"
MOCK_ANALYSIS_PATH = PROJECT_ROOT / "samples" / "demo_analysis.json"

DEFAULTS = {
    "AI_API_KEY": "",
    "AI_MODEL": "gpt-4.1-mini",
    "TRANSCRIPTION_API_KEY": "",
    "TRANSCRIPTION_MODEL": "gpt-4o-mini-transcribe",
    "MAX_AUDIO_FILE_MB": "25",
    "DATABASE_PATH": "data/calls.db",
    "UPLOADS_DIR": "data/uploads",
    "MOCK_MODE_ENABLED": "true",
}

URGENCY_VALUES = {"низкая", "средняя", "высокая", "не определено"}
LEAD_QUALITY_VALUES = {"холодный", "тёплый", "теплый", "горячий", "не определено"}
PURCHASE_INTENT_VALUES = {
    "просто интересуется",
    "сравнивает варианты",
    "планирует покупку",
    "готов приехать в магазин",
    "готов купить",
    "не определено",
}
RISK_VALUES = {"низкий", "средний", "высокий", "не определено"}


def _load_env_once() -> None:
    if load_dotenv:
        load_dotenv(PROJECT_ROOT / ".env")


def _get_streamlit_secret(name: str) -> Any:
    if st is None:
        return None
    try:
        return st.secrets.get(name)
    except Exception:
        return None


def get_setting(name: str, default: Any = None) -> Any:
    """Read setting from Streamlit secrets, .env, environment, then defaults."""
    secret_value = _get_streamlit_secret(name)
    if secret_value not in (None, ""):
        return secret_value

    _load_env_once()
    env_value = os.getenv(name)
    if env_value not in (None, ""):
        return env_value

    if default is not None:
        return default
    return DEFAULTS.get(name)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "да", "on"}


def is_ai_available() -> bool:
    return bool(str(get_setting("AI_API_KEY", "")).strip())


def is_mock_mode() -> bool:
    return _as_bool(get_setting("MOCK_MODE_ENABLED", "true")) or not is_ai_available()


def load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def load_mock_analysis() -> dict[str, Any]:
    with MOCK_ANALYSIS_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)
    data["is_mock"] = True
    return validate_analysis_schema(data)


def _extract_json_object(text: str) -> dict[str, Any]:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("AI вернул ответ без валидного JSON.")
        return json.loads(text[start : end + 1])


def _run_openai_analysis(transcript: str) -> dict[str, Any]:
    from openai import OpenAI

    api_key = str(get_setting("AI_API_KEY", "")).strip()
    model = str(get_setting("AI_MODEL", "gpt-4.1-mini")).strip() or "gpt-4.1-mini"
    prompt = load_prompt().replace("{{TRANSCRIPT}}", transcript)

    client = OpenAI(api_key=api_key)
    response = client.responses.create(
        model=model,
        input=prompt,
        temperature=0.2,
    )

    text = getattr(response, "output_text", "") or ""
    if not text:
        raise ValueError("AI вернул пустой ответ.")
    return _extract_json_object(text)


def analyze_call(transcript: str, force_mock: bool = False) -> dict[str, Any]:
    transcript = (transcript or "").strip()
    if force_mock:
        return load_mock_analysis()
    if not transcript:
        raise ValueError("Текст звонка пустой.")
    if len(transcript) < 40:
        raise ValueError("Текст звонка слишком короткий для анализа.")
    if not is_ai_available():
        raise RuntimeError(
            "AI_API_KEY не указан. Сейчас доступен только demo/mock mode. "
            "Для анализа реальных текстов добавьте API-ключ в .env или Streamlit Secrets."
        )

    data = _run_openai_analysis(transcript)
    data["is_mock"] = False
    return validate_analysis_schema(data)


def _ensure_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _ensure_object_list(value: Any, fields: list[str]) -> list[dict[str, Any]]:
    result = []
    for item in _ensure_list(value):
        if isinstance(item, dict):
            result.append({field: item.get(field) for field in fields})
    return result


def _normalize_choice(value: Any, allowed: set[str]) -> str:
    normalized = str(value or "").strip().lower()
    if normalized == "теплый":
        normalized = "тёплый"
    return normalized if normalized in allowed else "не определено"


def _clamp_confidence(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = 0.0
    return max(0.0, min(1.0, number))


def validate_analysis_schema(data: dict[str, Any] | None) -> dict[str, Any]:
    source = data if isinstance(data, dict) else {}
    budget = source.get("budget") if isinstance(source.get("budget"), dict) else {}

    normalized: dict[str, Any] = {
        "summary": source.get("summary") or "Резюме не определено.",
        "client_interest": _ensure_list(source.get("client_interest")),
        "mentioned_products": _ensure_object_list(
            source.get("mentioned_products"),
            ["name", "category", "attributes", "is_exact_model"],
        ),
        "product_categories": _ensure_list(source.get("product_categories")),
        "use_case": _ensure_list(source.get("use_case")),
        "budget": {
            "value": budget.get("value"),
            "currency": budget.get("currency") or "RUB",
            "text": budget.get("text") or "бюджет не назван",
            "is_explicitly_mentioned": bool(budget.get("is_explicitly_mentioned", False)),
        },
        "urgency": _normalize_choice(source.get("urgency"), URGENCY_VALUES),
        "purchase_intent": _normalize_choice(source.get("purchase_intent"), PURCHASE_INTENT_VALUES),
        "objections": _ensure_list(source.get("objections")),
        "next_step": source.get("next_step") or "Уточнить потребность клиента и предложить следующий контакт.",
        "recommended_message": source.get("recommended_message") or "Спасибо за обращение! Подготовим подходящие варианты и вернёмся с подборкой.",
        "follow_up_deadline": source.get("follow_up_deadline") or "не определено",
        "crm_tags": _ensure_list(source.get("crm_tags")),
        "lead_quality": _normalize_choice(source.get("lead_quality"), LEAD_QUALITY_VALUES),
        "risk_of_lost_lead": _normalize_choice(source.get("risk_of_lost_lead"), RISK_VALUES),
        "missing_info": _ensure_list(source.get("missing_info")),
        "manager_recommendation": source.get("manager_recommendation") or "Продолжить диалог и зафиксировать недостающую информацию.",
        "confidence_score": _clamp_confidence(source.get("confidence_score")),
        "evidence": _ensure_object_list(source.get("evidence"), ["field", "quote", "explanation"]),
        "is_mock": bool(source.get("is_mock", False)),
    }

    for product in normalized["mentioned_products"]:
        product["attributes"] = _ensure_list(product.get("attributes"))
        product["is_exact_model"] = bool(product.get("is_exact_model", False))

    return normalized
