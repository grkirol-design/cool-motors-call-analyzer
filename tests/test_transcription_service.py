from pathlib import Path

from services.transcription_service import save_uploaded_audio, transcribe_audio


class FakeUploadedFile:
    def __init__(self, name, content):
        self.name = name
        self._content = content

    def getvalue(self):
        return self._content


def test_audio_rejects_unsupported_format(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "calls.db"))
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))

    ok, message, path = save_uploaded_audio(FakeUploadedFile("call.txt", b"not audio"))

    assert ok is False
    assert "Неподдерживаемый формат" in message
    assert path is None


def test_audio_rejects_too_large_file(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "calls.db"))
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("MAX_AUDIO_FILE_MB", "0")

    ok, message, path = save_uploaded_audio(FakeUploadedFile("call.mp3", b"1"))

    assert ok is False
    assert "Файл слишком большой" in message
    assert path is None


def test_audio_saves_only_inside_uploads_dir(monkeypatch, tmp_path):
    uploads_dir = tmp_path / "uploads"
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "calls.db"))
    monkeypatch.setenv("UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setenv("MAX_AUDIO_FILE_MB", "25")

    ok, message, path = save_uploaded_audio(FakeUploadedFile("..\\call.mp3", b"audio"))

    assert ok, message
    saved_path = Path(path)
    assert saved_path.exists()
    assert uploads_dir in saved_path.parents


def test_transcription_without_key_returns_warning(monkeypatch, tmp_path):
    audio_path = tmp_path / "call.mp3"
    audio_path.write_bytes(b"audio")
    monkeypatch.delenv("TRANSCRIPTION_API_KEY", raising=False)

    ok, message, transcript = transcribe_audio(str(audio_path))

    assert ok is False
    assert "TRANSCRIPTION_API_KEY не указан" in message
    assert transcript is None
