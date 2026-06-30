from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from services.analysis_service import (
    analyze_call,
    get_setting,
    is_ai_available,
    is_mock_mode,
)
from services.export_service import export_to_csv, export_to_json
from services.storage_service import (
    get_all_analyses,
    get_database_path,
    get_history_table_records,
    init_db,
    save_analysis,
)
from services.transcription_service import (
    is_transcription_available,
    save_uploaded_audio,
    transcribe_audio,
)


PROJECT_ROOT = Path(__file__).resolve().parent
DEMO_CALL_PATH = PROJECT_ROOT / "samples" / "demo_call.txt"


def configure_page() -> None:
    st.set_page_config(
        page_title="Cool Motors Call Analyzer",
        page_icon="CM",
        layout="wide",
    )
    st.markdown(
        """
        <style>
        :root {
            --cool-graphite: #17191d;
            --cool-red: #c8242f;
            --cool-steel: #6d7480;
            --cool-ash: #f4f5f7;
            --cool-line: #d9dde3;
        }
        .main .block-container {
            padding-top: 1.6rem;
            max-width: 1220px;
        }
        .cool-header {
            background: linear-gradient(135deg, var(--cool-graphite), #2b2f36);
            border-left: 7px solid var(--cool-red);
            color: white;
            padding: 26px 30px;
            border-radius: 8px;
            margin-bottom: 18px;
        }
        .cool-header h1 {
            color: white;
            font-size: 2.15rem;
            margin: 0 0 6px 0;
            letter-spacing: 0;
        }
        .cool-header p {
            color: #dfe3e8;
            margin: 0;
            font-size: 1rem;
        }
        .tag-row span {
            display: inline-block;
            border: 1px solid var(--cool-line);
            border-left: 3px solid var(--cool-red);
            border-radius: 6px;
            padding: 5px 9px;
            margin: 3px 4px 3px 0;
            background: white;
            font-size: 0.92rem;
        }
        .small-muted {
            color: var(--cool-steel);
            font-size: 0.9rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header() -> None:
    st.markdown(
        """
        <div class="cool-header">
            <h1>Cool Motors Call Analyzer</h1>
            <p>AI-анализ звонков: интерес клиента, категории, теги и следующий шаг.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.warning(
        "Не загружайте реальные персональные данные без разрешения. "
        "Для демо используйте тестовые или обезличенные звонки."
    )
    if is_mock_mode():
        st.info(
            "Demo/mock mode включён: API-ключи не указаны или включён MOCK_MODE_ENABLED. "
            "Демо-звонок работает на заранее подготовленном анализе."
        )


def render_sidebar() -> None:
    history_count = len(get_all_analyses())
    st.sidebar.header("Состояние")
    st.sidebar.write(f"AI_API_KEY: {'подключён' if is_ai_available() else 'не подключён'}")
    st.sidebar.write(
        f"TRANSCRIPTION_API_KEY: {'подключён' if is_transcription_available() else 'не подключён'}"
    )
    st.sidebar.write(f"База: `{get_setting('DATABASE_PATH', 'data/calls.db')}`")
    st.sidebar.write(f"Записей в истории: **{history_count}**")
    st.sidebar.divider()
    st.sidebar.caption(
        "Для показа без ключей выберите режим демо-звонка: он загрузит тестовый разговор, "
        "вернёт готовый JSON-анализ и сохранит запись в SQLite."
    )


def _render_tags(items: list[Any]) -> None:
    if not items:
        st.caption("Не определено")
        return
    tags = "".join(f"<span>{escape(str(item))}</span>" for item in items)
    st.markdown(f"<div class='tag-row'>{tags}</div>", unsafe_allow_html=True)


def _analysis_to_json(analysis: dict[str, Any]) -> str:
    return json.dumps(analysis, ensure_ascii=False, indent=2)


def render_analysis_card(analysis: dict[str, Any]) -> None:
    st.subheader("Карточка клиента")

    metric_left, metric_mid, metric_right = st.columns(3)
    metric_left.metric("Качество лида", analysis.get("lead_quality", "не определено"))
    metric_mid.metric("Срочность", analysis.get("urgency", "не определено"))
    metric_right.metric("Риск потерять лида", analysis.get("risk_of_lost_lead", "не определено"))

    st.info(analysis.get("summary", "Резюме не определено."))

    left, right = st.columns([1.1, 0.9])
    with left:
        st.markdown("**Интерес клиента**")
        _render_tags(analysis.get("client_interest", []))

        st.markdown("**Категории товаров**")
        _render_tags(analysis.get("product_categories", []))

        st.markdown("**Назначение**")
        _render_tags(analysis.get("use_case", []))

        st.markdown("**Возражения**")
        _render_tags(analysis.get("objections", []))

        st.markdown("**CRM-теги**")
        _render_tags(analysis.get("crm_tags", []))

    with right:
        budget = analysis.get("budget", {})
        st.markdown("**Бюджет**")
        st.write(budget.get("text", "бюджет не назван"))

        st.markdown("**Намерение покупки**")
        st.write(analysis.get("purchase_intent", "не определено"))

        st.markdown("**Follow-up deadline**")
        st.write(analysis.get("follow_up_deadline", "не определено"))

        st.markdown("**Confidence score**")
        st.progress(float(analysis.get("confidence_score", 0.0)))
        st.caption(
            "Confidence score — это оценочная уверенность AI, а не точная математическая метрика. "
            "Используйте её как подсказку, а не как гарантированный показатель качества анализа."
        )

    st.success(f"Следующий шаг: {analysis.get('next_step', 'не определено')}")
    st.markdown("**Рекомендованное сообщение клиенту**")
    st.write(analysis.get("recommended_message", "не определено"))

    st.markdown("**Недостающая информация**")
    _render_tags(analysis.get("missing_info", []))

    st.markdown("**Рекомендация менеджеру**")
    st.write(analysis.get("manager_recommendation", "не определено"))

    products = analysis.get("mentioned_products", [])
    if products:
        st.markdown("**Упомянутые товары**")
        st.dataframe(pd.DataFrame(products), width="stretch", hide_index=True)

    evidence = analysis.get("evidence", [])
    if evidence:
        st.markdown("**Evidence**")
        st.dataframe(pd.DataFrame(evidence), width="stretch", hide_index=True)

    with st.expander("Raw JSON"):
        st.code(_analysis_to_json(analysis), language="json")


def _save_and_show(source_type: str, transcript: str, analysis: dict[str, Any], **kwargs: Any) -> None:
    ok, message, _record_id = save_analysis(source_type, transcript, analysis, **kwargs)
    if ok:
        st.session_state["last_analysis"] = analysis
        st.session_state["last_save_message"] = message
        st.session_state["last_save_ok"] = True
        st.session_state["last_analysis_source"] = source_type
        st.rerun()
    else:
        st.error(message)
        render_analysis_card(analysis)


def render_demo_mode() -> None:
    st.markdown("### Использовать демо-звонок")
    if st.button("Загрузить демо-звонок", type="secondary"):
        st.session_state["demo_transcript"] = DEMO_CALL_PATH.read_text(encoding="utf-8")

    transcript = st.session_state.get("demo_transcript", "")
    if transcript:
        st.text_area("Текст демо-звонка", value=transcript, height=260, disabled=True)
        if st.button("Проанализировать демо-звонок", type="primary"):
            try:
                analysis = analyze_call(transcript, force_mock=True)
                _save_and_show(
                    "demo_call",
                    transcript,
                    analysis,
                    source_filename="samples/demo_call.txt",
                    processing_status="saved",
                )
            except Exception as exc:
                st.error(f"Не удалось выполнить демо-анализ: {exc}")
    else:
        st.caption("Нажмите кнопку загрузки, чтобы показать подготовленный тестовый разговор.")


def render_manual_text_mode() -> None:
    st.markdown("### Вставить текст звонка")
    transcript = st.text_area("Текст звонка", height=260, placeholder="Вставьте обезличенный текст разговора...")
    if st.button("Проанализировать текст", type="primary"):
        if not transcript.strip():
            st.warning("Текст звонка пустой.")
            return
        if len(transcript.strip()) < 40:
            st.warning("Текст слишком короткий для анализа.")
            return
        if not is_ai_available():
            st.warning(
                "AI_API_KEY не указан. Сейчас доступен только demo/mock mode. "
                "Для анализа реальных текстов добавьте API-ключ в .env или Streamlit Secrets."
            )
            st.info("Для демонстрации выберите режим «Использовать демо-звонок».")
            return
        try:
            with st.spinner("AI анализирует текст звонка..."):
                analysis = analyze_call(transcript)
            _save_and_show("manual_text", transcript, analysis, processing_status="saved")
        except Exception as exc:
            st.error(f"Ошибка AI-анализа: {exc}")


def render_manual_audio_mode() -> None:
    st.markdown("### Загрузить аудио")
    uploaded_file = st.file_uploader("Аудиофайл звонка", type=["mp3", "wav", "m4a"])
    if st.button("Транскрибировать и проанализировать", type="primary"):
        if uploaded_file is None:
            st.warning("Загрузите аудиофайл mp3, wav или m4a.")
            return

        saved, save_message, relative_path = save_uploaded_audio(uploaded_file)
        if not saved:
            st.error(save_message)
            return
        st.success(save_message)

        if not is_transcription_available():
            st.warning(
                "TRANSCRIPTION_API_KEY не указан. Реальная транскрибация аудио недоступна. "
                "Для демо используйте подготовленный демо-звонок."
            )
            return

        with st.spinner("Транскрибируем аудио..."):
            transcribed, message, transcript = transcribe_audio(relative_path or "")
        if not transcribed or not transcript:
            st.error(message)
            return

        st.success(message)
        st.text_area("Транскрипт", value=transcript, height=220, disabled=True)

        if not is_ai_available():
            st.warning(
                "AI_API_KEY не указан. Транскрипт получен, но анализ реального текста недоступен."
            )
            return

        try:
            with st.spinner("AI анализирует транскрипт..."):
                analysis = analyze_call(transcript)
            _save_and_show(
                "manual_audio",
                transcript,
                analysis,
                source_filename=uploaded_file.name,
                audio_file_path=relative_path,
                processing_status="saved",
            )
        except Exception as exc:
            st.error(f"Ошибка анализа транскрипта: {exc}")


def render_analysis_tab() -> None:
    mode = st.radio(
        "Режим работы",
        ["Использовать демо-звонок", "Вставить текст звонка", "Загрузить аудио"],
        horizontal=True,
    )
    if mode == "Использовать демо-звонок":
        render_demo_mode()
    elif mode == "Вставить текст звонка":
        render_manual_text_mode()
    else:
        render_manual_audio_mode()

    last_analysis = st.session_state.get("last_analysis")
    last_save_message = st.session_state.pop("last_save_message", None)
    last_save_ok = st.session_state.pop("last_save_ok", None)
    if last_save_message:
        if last_save_ok:
            st.success(last_save_message)
        else:
            st.error(last_save_message)
    if last_analysis:
        st.divider()
        render_analysis_card(last_analysis)


def render_history_tab() -> None:
    st.subheader("История обработанных звонков")
    records = get_history_table_records()
    if not records:
        st.info("История пока пустая. Проанализируйте демо-звонок, чтобы появилась первая запись.")
        return
    columns = [
        "created_at",
        "source_type",
        "summary",
        "product_categories",
        "budget_text",
        "urgency",
        "purchase_intent",
        "lead_quality",
        "risk_of_lost_lead",
        "next_step",
        "crm_tags",
        "is_mock",
    ]
    header = "".join(f"<th>{escape(column)}</th>" for column in columns)
    rows = []
    for record in records:
        cells = "".join(f"<td>{escape(str(record.get(column, '') or ''))}</td>" for column in columns)
        rows.append(f"<tr>{cells}</tr>")
    history_html = f"<table><thead><tr>{header}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    st.markdown(history_html, unsafe_allow_html=True)

    with st.expander("Очистить историю"):
        st.warning("Очистка удалит записи из локальной SQLite-базы.")
        st.caption("Для MVP кнопка доступна только после подтверждения флажком.")
        confirm = st.checkbox("Я понимаю, что история будет очищена")
        if st.button("Очистить историю", disabled=not confirm):
            from services.storage_service import clear_history

            ok, message = clear_history()
            if ok:
                st.success(message)
                st.rerun()
            else:
                st.error(message)


def render_export_tab() -> None:
    st.subheader("Экспорт результатов")
    records = get_all_analyses()
    if not records:
        st.info("Пока нечего экспортировать. Сначала сохраните хотя бы один анализ.")
        return

    table_records = get_history_table_records()
    col_csv, col_json = st.columns(2)
    with col_csv:
        st.download_button(
            "Скачать CSV",
            data=export_to_csv(table_records),
            file_name="cool_motors_call_analyses.csv",
            mime="text/csv",
            width="stretch",
        )
    with col_json:
        st.download_button(
            "Скачать JSON",
            data=export_to_json(records),
            file_name="cool_motors_call_analyses.json",
            mime="application/json",
            width="stretch",
        )


def render_about_tab() -> None:
    st.subheader("О проекте")
    st.write(
        "Cool Motors Call Analyzer — MVP для AI-анализа звонков магазина мотоэкипировки. "
        "Он превращает разговор в карточку клиента: интерес, категории, теги, следующий шаг и сообщение для follow-up."
    )
    st.info("Цепочка: звонок → транскрибация → AI-анализ → карточка клиента → таблица → экспорт.")
    st.write(
        "Битрикс будет подключён позже как один из источников звонков. "
        "В текущем MVP нет реальной интеграции, записи в CRM и кнопок, которые ничего не делают."
    )
    st.markdown(
        """
        **Готовые источники сейчас**
        - demo_call
        - manual_text
        - manual_audio

        **Будущий источник**
        - bitrix
        """
    )


def main() -> None:
    configure_page()
    init_ok, init_message = init_db()
    render_header()
    if not init_ok:
        st.error(init_message)

    render_sidebar()

    tabs = st.tabs(["Анализ звонка", "История", "Экспорт", "О проекте"])
    with tabs[0]:
        render_analysis_tab()
    with tabs[1]:
        render_history_tab()
    with tabs[2]:
        render_export_tab()
    with tabs[3]:
        render_about_tab()


if __name__ == "__main__":
    main()
