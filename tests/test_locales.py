"""Tests for localized interface texts."""

from app.locales import en, it, ru
from app.locales.translator import get_text


def test_welcome_text_ru() -> None:
    assert get_text("welcome", "ru") == (
        "Добро пожаловать в VoiceLingua Bot!\n"
        "\n"
        "Я помогу расшифровать аудио, перевести текст и выделить основные тезисы."
    )


def test_welcome_text_en() -> None:
    assert get_text("welcome", "en") == (
        "Welcome to VoiceLingua Bot!\n"
        "\n"
        "I can transcribe audio, translate text, and extract key points."
    )


def test_welcome_text_it() -> None:
    assert get_text("welcome", "it") == (
        "Benvenuto in VoiceLingua Bot!\n"
        "\n"
        "Posso trascrivere audio, tradurre testi ed estrarre i punti principali."
    )


def test_choose_translation_direction_texts() -> None:
    assert get_text("choose_translation_direction", "ru") == "Выберите направление перевода:"
    assert get_text("choose_translation_direction", "en") == "Choose the translation direction:"
    assert get_text("choose_translation_direction", "it") == (
        "Seleziona la direzione della traduzione:"
    )
    assert get_text("choose_audio_language", "ru") == "Выберите язык аудиозаписи:"
    assert get_text("choose_audio_language", "en") == "Choose the audio language:"
    assert get_text("choose_audio_language", "it") == "Seleziona la lingua dell’audio:"
    assert get_text("feature_coming_soon", "ru") == (
        "Эта функция будет добавлена на следующем этапе."
    )
    assert get_text("feature_coming_soon", "en") == (
        "This feature will be added in the next stage."
    )
    assert get_text("feature_coming_soon", "it") == (
        "Questa funzione sarà aggiunta nella fase successiva."
    )


def test_locale_keys_match_across_languages() -> None:
    assert set(ru.TEXTS) == set(en.TEXTS) == set(it.TEXTS)


def test_document_translation_prompt_texts() -> None:
    assert get_text("choose_translation_source", "ru") == "Выберите источник перевода:"
    assert get_text("choose_translation_source", "en") == "Choose what you want to translate:"
    assert get_text("btn_translation_send_document", "ru") == "📄 Загрузить документ"
    assert get_text("btn_translation_send_document", "en") == "📄 Upload a document"
    assert get_text("btn_translation_send_document", "it") == "📄 Carica un documento"
    assert get_text("document_translation_started", "ru").startswith("Документ принят.")
    assert get_text("error_document_translation_empty", "en") == (
        "The document contains no text to translate."
    )
    assert get_text("error_legacy_word_doc", "ru") == (
        "Старый формат Word .doc пока не поддерживается. "
        "Откройте документ в Word и сохраните его в формате .docx."
    )
    assert get_text("error_legacy_word_doc", "en") == (
        "The old Word .doc format is not supported yet. "
        "Open the document in Word and save it as .docx."
    )
    assert get_text("error_legacy_word_doc", "it") == (
        "Il vecchio formato Word .doc non è ancora supportato. "
        "Apri il documento in Word e salvalo in formato .docx."
    )
    assert get_text("btn_choose_correct_direction", "it") == "Scegli la direzione corretta"


def test_summary_prompt_texts() -> None:
    assert get_text("choose_summary_language", "ru") == "Выберите язык исходного текста:"
    assert get_text("choose_summary_language", "en") == "Choose the source text language:"
    assert get_text("choose_summary_language", "it") == "Seleziona la lingua del testo originale:"
    assert get_text("btn_key_points", "ru") == "📋 Получить тезисы"
    assert get_text("btn_key_points", "en") == "📋 Extract key points"
    assert get_text("btn_key_points", "it") == "📋 Estrai i punti principali"
    assert get_text("choose_summary_source", "ru") == "Выберите источник текста:"
    assert get_text("choose_summary_source", "en") == "Choose the text source:"
    assert get_text("choose_summary_source", "it") == "Seleziona la fonte del testo:"
