"""English interface texts."""

TEXTS: dict[str, str] = {
    "choose_language": (
        "Choose your language\n"
        "Выберите язык\n"
        "Scegli la lingua"
    ),
    "welcome": (
        "Welcome to VoiceLingua Bot!\n"
        "\n"
        "I can transcribe audio, translate text, and extract key points."
    ),
    "btn_transcribe": "🎙 Transcribe audio",
    "btn_translate": "🌐 Translate text",
    "btn_key_points": "📋 Extract key points",
    "btn_change_language": "⚙️ Change language",
    "btn_help": "❓ Help",
    "feature_coming_soon": "This feature will be added in the next stage.",
    "help": (
        "VoiceLingua Bot supports Russian, English, and Italian.\n"
        "\n"
        "Available features:\n"
        "• audio transcription;\n"
        "• text translation;\n"
        "• key point extraction."
    ),
    "choose_audio_language": "Choose the audio language:",
    "send_audio_ru": "Отправьте голосовое сообщение или аудиофайл на русском языке.",
    "send_audio_en": "Send a voice message or an audio file in English.",
    "send_audio_it": "Invia un messaggio vocale o un file audio in italiano.",
    "btn_cancel": "↩️ Cancel",
    "btn_result_key_points": "📋 Extract key points",
    "btn_result_translate": "🌐 Translate",
    "btn_result_new_audio": "🎙 New audio",
    "processing_audio": "⏳ Processing the audio. Please wait…",
    "transcription_header": "📝 Transcription:",
    "waiting_invalid_content": "Please send a voice message or an audio file.",
    "error_unsupported_format": (
        "This format is not supported. Please send a voice message or an audio file."
    ),
    "error_file_too_large": "The file is too large. The maximum size is {max_mb} MB.",
    "error_empty_or_corrupt": (
        "The file is empty or damaged. Please send another audio file."
    ),
    "error_ffmpeg_missing": (
        "Voice messages cannot be processed right now. "
        "Please send an MP3, WAV, or M4A file."
    ),
    "error_conversion": (
        "The audio file could not be processed. Please try another file."
    ),
    "error_openai_unavailable": (
        "The transcription service is temporarily unavailable. Please try again later."
    ),
    "error_invalid_api_key": (
        "The service is temporarily unavailable. Please try again later."
    ),
    "error_timeout": "The request timed out. Please try a shorter audio file.",
    "error_empty_transcription": (
        "No speech could be recognized in this file. Please try another recording."
    ),
    "error_unexpected": "Something went wrong. Please try again or return to the menu.",
    "error_service_unavailable": (
        "The service is temporarily unavailable. Please try again later."
    ),
    "choose_translation_direction": "Choose the translation direction:",
    "send_text_for_translation": (
        "Send the text you want to translate.\n"
        "To cancel, send /cancel."
    ),
    "processing_translation": "⏳ Translating the text. Please wait…",
    "translation_header": "🌐 Translation:",
    "btn_translate_another": "🌐 Translate another text",
    "btn_result_main_menu": "🏠 Main menu",
    "waiting_invalid_translation": "Please send a text message to translate.",
    "error_empty_text": "The text is empty. Please send the text you want to translate.",
    "error_text_too_long": (
        "The text is too long. The maximum length is {max_chars} characters."
    ),
    "error_invalid_direction": (
        "This translation direction is not available. Please choose another one."
    ),
    "error_model_unavailable": (
        "The translation service is temporarily unavailable. Please try again later."
    ),
    "error_rate_limit": "The service is busy right now. Please try again later.",
    "error_timeout_translation": (
        "The request timed out. Please try again or send a shorter text."
    ),
    "error_translation_unavailable": (
        "The translation service is temporarily unavailable. Please try again later."
    ),
    "error_empty_translation": "The translation could not be generated. Please try again.",
    "transcription_unavailable": (
        "The transcription is no longer available. Please send the audio again."
    ),
    "choose_summary_language": "Choose the source text language:",
    "send_text_for_summary": (
        "Send the text from which you want to extract the key points.\n"
        "To cancel, send /cancel."
    ),
    "processing_summary": "⏳ Extracting key points. Please wait…",
    "summary_header": "📋 Key points:",
    "btn_translate_summary": "🌐 Translate key points",
    "btn_summary_another": "📋 Another text",
    "summary_word_question": "Would you like to receive the key points as a Word document?",
    "btn_summary_word_yes": "Yes, get Word",
    "btn_summary_word_no": "No",
    "summary_word_creating": "⏳ Creating the Word document…",
    "summary_word_ready": "Your Word document with the key points is ready.",
    "summary_word_unavailable": (
        "The key points are no longer available. Please generate them again."
    ),
    "error_summary_word_creation": (
        "The Word document could not be created. Please try again."
    ),
    "error_summary_word_send": (
        "The Word document could not be sent. Please try again."
    ),
    "btn_summary_word_retry": "Try again",
    "waiting_invalid_summary": "Please send a text message to extract key points.",
    "error_text_too_short": "The text is too short to extract meaningful key points.",
    "error_unsupported_summary_language": "This language is not supported.",
    "error_timeout_summary": (
        "The request timed out. Please try again or send a shorter text."
    ),
    "error_summary_unavailable": (
        "The key points service is temporarily unavailable. Please try again later."
    ),
    "error_invalid_summary": "The key points could not be generated. Please try again.",
    "error_too_few_points": (
        "Not enough key points could be generated. Please try another text."
    ),
    "error_too_many_points": "The key points could not be generated. Please try again.",
    "stored_translation_unavailable": (
        "The translation is no longer available. Please translate the text again."
    ),
    "summary_unavailable": "The key points are no longer available. Please send the text again.",
    "choose_summary_source": "Choose the text source:",
    "btn_summary_type_text": "⌨️ Enter text",
    "btn_summary_send_document": "📄 Send a document",
    "btn_summary_another_document": "📄 Upload another document",
    "send_document_for_summary": (
        "Send a PDF, DOCX, or TXT document.\n"
        "To cancel, send /cancel."
    ),
    "processing_document": "⏳ Processing the document. Please wait…",
    "waiting_invalid_document": "Please send a PDF, DOCX, or TXT document.",
    "error_unsupported_document": (
        "This format is not supported. Please send a PDF, DOCX, or TXT file."
    ),
    "error_document_too_large": "The file is too large. The maximum size is {max_mb} MB.",
    "error_too_many_pages": (
        "The PDF has too many pages. The maximum is {max_pages} pages."
    ),
    "error_pdf_encrypted": (
        "This PDF is password-protected. Please send a file without protection."
    ),
    "error_file_corrupt": "The file is damaged. Please send another document.",
    "error_docx_unreadable": "The DOCX file could not be read. Please send another file.",
    "error_txt_encoding": (
        "The text file could not be read. Please save it as UTF-8 and try again."
    ),
    "error_document_no_text": "The document does not contain text to extract key points from.",
    "error_pdf_scanned": (
        "This PDF looks like a scan. Text recognition is not supported yet."
    ),
    "error_document_language": (
        "Documents in Russian, English, and Italian are supported."
    ),
    "error_document_too_long": (
        "The document is too long. The maximum length is {max_chars} characters."
    ),
    "error_too_many_chunks": (
        "The document is too long. Please reduce the text and send the file again."
    ),
    "error_document_download": "The file could not be downloaded. Please send it again.",
    "error_content_mismatch": (
        "The file contents do not match the format. Please send a valid PDF, DOCX, or TXT file."
    ),
    "choose_translation_source": "Choose what you want to translate:",
    "btn_translation_type_text": "⌨️ Type text",
    "btn_translation_send_document": "📄 Upload a document",
    "send_document_for_translation": (
        "Send a PDF, DOCX, or TXT document.\n"
        "A large document may take several minutes.\n"
        "To cancel, send /cancel."
    ),
    "document_translation_started": (
        "The document has been received. Starting the translation. This may take several minutes."
    ),
    "document_translation_read": "The document has been read. Preparing the translation…",
    "document_translation_progress": "Translated {current} of {total} parts.",
    "document_translation_building": "Building the output file…",
    "document_translation_done": "The translation is complete.",
    "document_translation_preserving": (
        "The document is being translated with its structure preserved."
    ),
    "document_translation_validating": "Checking the document structure…",
    "document_translation_partial_formatting": (
        "Complex formatting was preserved only in part."
    ),
    "error_document_translation_corrupt": (
        "The document is damaged. Please send another file."
    ),
    "error_document_translation_structure": (
        "The document structure could not be preserved. Please try another file."
    ),
    "error_document_translation_unreadable": (
        "The resulting Word file could not be opened. Please try another document."
    ),
    "btn_translate_document_other": "🌐 Translate this document into another language",
    "btn_translation_another_document": "📄 Translate another document",
    "waiting_invalid_document_translation": (
        "Please send a PDF, DOCX, or TXT document."
    ),
    "error_document_language_mismatch": (
        "The document language does not match the selected source language ({language}). "
        "Choose the correct direction and send the file again."
    ),
    "error_document_translation_incomplete": (
        "The full document translation could not be obtained. Please try again."
    ),
    "error_document_translation_build": (
        "The output file could not be created. Please try another document."
    ),
    "error_document_translation_send": (
        "The file could not be sent. Please try again."
    ),
    "error_document_translation_timeout": (
        "The translation took too long. Please try a shorter document."
    ),
    "confirm_document_language": (
        "The language of this short document could not be detected reliably. "
        "Please confirm that the source language is {language}."
    ),
    "btn_confirm_document_language": "Confirm language: {language}",
    "btn_choose_correct_direction": "Choose the correct direction",
    "error_document_translation_too_long": (
        "The document is too long to translate. The maximum is {max_chars} characters."
    ),
    "error_document_translation_empty": "The document contains no text to translate.",
    "error_legacy_word_doc": (
        "The old Word .doc format is not supported yet. "
        "Open the document in Word and save it as .docx."
    ),
    "admin_panel": "Administrator panel",
    "btn_admin_statistics": "Statistics",
    "btn_admin_clients_csv": "Clients CSV",
    "btn_admin_current_log": "Current log",
    "btn_admin_logs_zip": "Logs archive ZIP",
    "btn_admin_close": "Close",
    "admin_disabled": "The administrative section is disabled.",
    "admin_access_denied": "Access denied.",
    "admin_preparing_file": "Preparing the file…",
    "admin_no_users": "There are no users yet.",
    "admin_export_complete": "Export completed.",
    "admin_log_not_found": "The log has not been created yet.",
    "admin_logs_not_found": "No logs are available.",
    "admin_file_too_large": "The file is too large to send.",
    "admin_database_error": "The database could not be read.",
    "admin_csv_error": "The CSV file could not be created.",
    "admin_zip_error": "The ZIP archive could not be created.",
    "admin_log_error": "The log could not be read.",
    "admin_send_error": "The file could not be sent.",
    "admin_retry_later": "Please try again later.",
    "admin_closed": "The administrator panel is closed.",
    "admin_statistics": (
        "User statistics\n\n"
        "Total users: {total}\n"
        "New today: {today}\n"
        "New in the last 7 days: {last_7}\n"
        "New in the last 30 days: {last_30}\n"
        "Russian interface: {ru}\n"
        "English interface: {en}\n"
        "Italian interface: {it}\n"
        "First user: {first}\n"
        "Latest new user: {last}"
    ),
}
