from __future__ import annotations

from pathlib import Path
from time import time
from typing import Any

from openai import OpenAI

from services.analysis_service import get_setting
from services.storage_service import ensure_data_dirs, get_uploads_dir


SUPPORTED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a"}


def is_transcription_available() -> bool:
    return bool(str(get_setting("TRANSCRIPTION_API_KEY", "")).strip())


def _max_audio_bytes() -> int:
    try:
        megabytes = int(get_setting("MAX_AUDIO_FILE_MB", "25"))
    except (TypeError, ValueError):
        megabytes = 25
    return megabytes * 1024 * 1024


def save_uploaded_audio(uploaded_file: Any) -> tuple[bool, str, str | None]:
    ok, message = ensure_data_dirs()
    if not ok:
        return False, message, None

    original_name = Path(uploaded_file.name).name
    extension = Path(original_name).suffix.lower()
    if extension not in SUPPORTED_AUDIO_EXTENSIONS:
        return False, "Неподдерживаемый формат аудио. Загрузите mp3, wav или m4a.", None

    file_bytes = uploaded_file.getvalue()
    if len(file_bytes) > _max_audio_bytes():
        return False, "Файл слишком большой. Проверьте ограничение MAX_AUDIO_FILE_MB.", None

    safe_name = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in original_name)
    filename = f"{int(time())}_{safe_name}"
    destination = get_uploads_dir() / filename
    try:
        destination.write_bytes(file_bytes)
        try:
            stored_path = str(destination.relative_to(Path.cwd()))
        except ValueError:
            stored_path = str(destination)
        return True, "Аудиофайл сохранён.", stored_path
    except Exception as exc:
        return False, f"Не удалось сохранить аудиофайл: {exc}", None


def transcribe_audio(file_path: str) -> tuple[bool, str, str | None]:
    if not is_transcription_available():
        return (
            False,
            "TRANSCRIPTION_API_KEY не указан. Реальная транскрибация аудио недоступна. Для демо используйте подготовленный демо-звонок.",
            None,
        )

    api_key = str(get_setting("TRANSCRIPTION_API_KEY", "")).strip()
    model = str(get_setting("TRANSCRIPTION_MODEL", "gpt-4o-mini-transcribe")).strip() or "gpt-4o-mini-transcribe"
    path = Path(file_path)
    if not path.exists():
        return False, "Аудиофайл не найден.", None

    try:
        client = OpenAI(api_key=api_key)
        with path.open("rb") as audio:
            result = client.audio.transcriptions.create(model=model, file=audio)
        transcript = getattr(result, "text", "") or ""
        if not transcript.strip():
            return False, "Сервис транскрибации вернул пустой текст.", None
        return True, "Транскрибация готова.", transcript
    except Exception as exc:
        return False, f"Ошибка транскрибации: {exc}", None
