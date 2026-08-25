"""Italian interface texts."""

TEXTS: dict[str, str] = {
    "choose_language": (
        "Choose your language\n"
        "Выберите язык\n"
        "Scegli la lingua"
    ),
    "welcome": (
        "Benvenuto in VoiceLingua Bot!\n"
        "\n"
        "Posso trascrivere audio, tradurre testi ed estrarre i punti principali."
    ),
    "btn_transcribe": "🎙 Trascrivi audio",
    "btn_translate": "🌐 Traduci testo",
    "btn_key_points": "📋 Estrai i punti principali",
    "btn_change_language": "⚙️ Cambia lingua",
    "btn_help": "❓ Aiuto",
    "feature_coming_soon": "Questa funzione sarà aggiunta nella fase successiva.",
    "help": (
        "VoiceLingua Bot supporta russo, inglese e italiano.\n"
        "\n"
        "Funzioni disponibili:\n"
        "• trascrizione audio;\n"
        "• traduzione del testo;\n"
        "• estrazione dei punti principali."
    ),
    "choose_audio_language": "Seleziona la lingua dell’audio:",
    "send_audio_ru": "Отправьте голосовое сообщение или аудиофайл на русском языке.",
    "send_audio_en": "Send a voice message or an audio file in English.",
    "send_audio_it": "Invia un messaggio vocale o un file audio in italiano.",
    "btn_cancel": "↩️ Annulla",
    "btn_result_key_points": "📋 Estrai i punti principali",
    "btn_result_translate": "🌐 Traduci",
    "btn_result_new_audio": "🎙 Nuovo audio",
    "processing_audio": "⏳ Elaborazione dell’audio in corso. Attendi…",
    "transcription_header": "📝 Trascrizione:",
    "waiting_invalid_content": "Invia un messaggio vocale o un file audio.",
    "error_unsupported_format": (
        "Questo formato non è supportato. Invia un messaggio vocale o un file audio."
    ),
    "error_file_too_large": (
        "Il file è troppo grande. La dimensione massima è di {max_mb} MB."
    ),
    "error_empty_or_corrupt": (
        "Il file è vuoto o danneggiato. Invia un altro file audio."
    ),
    "error_ffmpeg_missing": (
        "Impossibile elaborare i messaggi vocali. "
        "Invia un file audio in formato MP3, WAV o M4A."
    ),
    "error_conversion": "Impossibile elaborare il file audio. Prova con un altro file.",
    "error_openai_unavailable": (
        "Il servizio di trascrizione è temporaneamente non disponibile. Riprova più tardi."
    ),
    "error_invalid_api_key": (
        "Il servizio è temporaneamente non disponibile. Riprova più tardi."
    ),
    "error_timeout": "Tempo di attesa superato. Prova a inviare un file più breve.",
    "error_empty_transcription": (
        "Impossibile riconoscere il parlato in questo file. Prova un’altra registrazione."
    ),
    "error_unexpected": "Si è verificato un errore. Riprova o torna al menu.",
    "error_service_unavailable": (
        "Il servizio è temporaneamente non disponibile. Riprova più tardi."
    ),
    "choose_translation_direction": "Seleziona la direzione della traduzione:",
    "send_text_for_translation": (
        "Invia il testo da tradurre.\n"
        "Per annullare, invia /cancel."
    ),
    "processing_translation": "⏳ Traduzione del testo in corso. Attendi…",
    "translation_header": "🌐 Traduzione:",
    "btn_translate_another": "🌐 Traduci un altro testo",
    "btn_result_main_menu": "🏠 Menu principale",
    "waiting_invalid_translation": "Invia un messaggio di testo da tradurre.",
    "error_empty_text": "Il testo è vuoto. Invia il testo da tradurre.",
    "error_text_too_long": (
        "Il testo è troppo lungo. La lunghezza massima è di {max_chars} caratteri."
    ),
    "error_invalid_direction": (
        "Questa direzione di traduzione non è disponibile. Scegline un’altra."
    ),
    "error_model_unavailable": (
        "Il servizio di traduzione è temporaneamente non disponibile. Riprova più tardi."
    ),
    "error_rate_limit": "Il servizio è al momento occupato. Riprova più tardi.",
    "error_timeout_translation": (
        "Tempo di attesa superato. Riprova o invia un testo più breve."
    ),
    "error_translation_unavailable": (
        "Il servizio di traduzione è temporaneamente non disponibile. Riprova più tardi."
    ),
    "error_empty_translation": "Impossibile ottenere la traduzione. Riprova.",
    "transcription_unavailable": (
        "La trascrizione non è più disponibile. Invia nuovamente l’audio."
    ),
    "choose_summary_language": "Seleziona la lingua del testo originale:",
    "send_text_for_summary": (
        "Invia il testo da cui vuoi estrarre i punti principali.\n"
        "Per annullare, invia /cancel."
    ),
    "processing_summary": "⏳ Estrazione dei punti principali in corso. Attendi…",
    "summary_header": "📋 Punti principali:",
    "btn_translate_summary": "🌐 Traduci i punti principali",
    "btn_summary_another": "📋 Altro testo",
    "summary_word_question": "Vuoi ricevere i punti chiave in un documento Word?",
    "btn_summary_word_yes": "Sì, scarica Word",
    "btn_summary_word_no": "No",
    "summary_word_creating": "⏳ Creazione del documento Word in corso…",
    "summary_word_ready": "Il documento Word con i punti chiave è pronto.",
    "summary_word_unavailable": (
        "I punti chiave non sono più disponibili. Generali nuovamente."
    ),
    "error_summary_word_creation": (
        "Impossibile creare il documento Word. Riprova."
    ),
    "error_summary_word_send": "Impossibile inviare il documento Word. Riprova.",
    "btn_summary_word_retry": "Riprova",
    "waiting_invalid_summary": (
        "Invia un messaggio di testo per estrarre i punti principali."
    ),
    "error_text_too_short": (
        "Il testo è troppo breve per estrarre punti principali significativi."
    ),
    "error_unsupported_summary_language": "Questa lingua non è supportata.",
    "error_timeout_summary": (
        "Tempo di attesa superato. Riprova o invia un testo più breve."
    ),
    "error_summary_unavailable": (
        "Il servizio dei punti principali è temporaneamente non disponibile. Riprova più tardi."
    ),
    "error_invalid_summary": "Impossibile generare i punti principali. Riprova.",
    "error_too_few_points": (
        "Non è stato possibile generare abbastanza punti principali. Prova un altro testo."
    ),
    "error_too_many_points": "Impossibile generare i punti principali. Riprova.",
    "stored_translation_unavailable": (
        "La traduzione non è più disponibile. Esegui di nuovo la traduzione."
    ),
    "summary_unavailable": (
        "I punti principali non sono più disponibili. Invia di nuovo il testo."
    ),
    "choose_summary_source": "Seleziona la fonte del testo:",
    "btn_summary_type_text": "⌨️ Inserisci il testo",
    "btn_summary_send_document": "📄 Invia un documento",
    "btn_summary_another_document": "📄 Carica un altro documento",
    "send_document_for_summary": (
        "Invia un documento in formato PDF, DOCX o TXT.\n"
        "Per annullare, invia /cancel."
    ),
    "processing_document": "⏳ Elaborazione del documento in corso. Attendi…",
    "waiting_invalid_document": "Invia un documento in formato PDF, DOCX o TXT.",
    "error_unsupported_document": (
        "Questo formato non è supportato. Invia un file PDF, DOCX o TXT."
    ),
    "error_document_too_large": (
        "Il file è troppo grande. La dimensione massima è di {max_mb} MB."
    ),
    "error_too_many_pages": (
        "Il PDF contiene troppe pagine. Il massimo è di {max_pages} pagine."
    ),
    "error_pdf_encrypted": (
        "Questo PDF è protetto da password. Invia un file senza protezione."
    ),
    "error_file_corrupt": "Il file è danneggiato. Invia un altro documento.",
    "error_docx_unreadable": "Impossibile leggere il file DOCX. Invia un altro file.",
    "error_txt_encoding": (
        "Impossibile leggere il file di testo. Salvalo in UTF-8 e riprova."
    ),
    "error_document_no_text": (
        "Il documento non contiene testo da cui estrarre i punti principali."
    ),
    "error_pdf_scanned": (
        "Questo PDF sembra una scansione. Il riconoscimento del testo non è ancora supportato."
    ),
    "error_document_language": (
        "Sono supportati documenti in russo, inglese e italiano."
    ),
    "error_document_too_long": (
        "Il documento è troppo lungo. La lunghezza massima è di {max_chars} caratteri."
    ),
    "error_too_many_chunks": (
        "Il documento è troppo lungo. Riduci il testo e invia di nuovo il file."
    ),
    "error_document_download": "Impossibile scaricare il file. Invia di nuovo il documento.",
    "error_content_mismatch": (
        "Il contenuto del file non corrisponde al formato. Invia un PDF, DOCX o TXT valido."
    ),
    "choose_translation_source": "Seleziona cosa vuoi tradurre:",
    "btn_translation_type_text": "⌨️ Inserisci il testo",
    "btn_translation_send_document": "📄 Carica un documento",
    "send_document_for_translation": (
        "Invia un documento in formato PDF, DOCX o TXT.\n"
        "Un documento grande può richiedere alcuni minuti.\n"
        "Per annullare, invia /cancel."
    ),
    "document_translation_started": (
        "Documento ricevuto. Avvio la traduzione. Potrebbero volerci alcuni minuti."
    ),
    "document_translation_read": "Documento letto. Preparo la traduzione…",
    "document_translation_progress": "Tradotte {current} di {total} parti.",
    "document_translation_building": "Creazione del file finale…",
    "document_translation_done": "Traduzione completata.",
    "document_translation_preserving": (
        "Il documento viene tradotto conservando la struttura."
    ),
    "document_translation_validating": "Verifica della struttura del documento…",
    "document_translation_partial_formatting": (
        "La formattazione complessa è stata conservata solo in parte."
    ),
    "error_document_translation_corrupt": (
        "Il documento è danneggiato. Invia un altro file."
    ),
    "error_document_translation_structure": (
        "Impossibile conservare la struttura del documento. Prova con un altro file."
    ),
    "error_document_translation_unreadable": (
        "Impossibile aprire il file Word finale. Prova con un altro documento."
    ),
    "btn_translate_document_other": "🌐 Traduci questo documento in un’altra lingua",
    "btn_translation_another_document": "📄 Traduci un altro documento",
    "waiting_invalid_document_translation": (
        "Invia un documento in formato PDF, DOCX o TXT."
    ),
    "error_document_language_mismatch": (
        "La lingua del documento non corrisponde alla lingua di partenza selezionata ({language}). "
        "Scegli la direzione corretta e invia di nuovo il file."
    ),
    "error_document_translation_incomplete": (
        "Impossibile ottenere la traduzione completa del documento. Riprova."
    ),
    "error_document_translation_build": (
        "Impossibile creare il file finale. Prova con un altro documento."
    ),
    "error_document_translation_send": (
        "Impossibile inviare il file. Riprova."
    ),
    "error_document_translation_timeout": (
        "La traduzione ha richiesto troppo tempo. Prova con un documento più breve."
    ),
    "confirm_document_language": (
        "Non è stato possibile rilevare in modo affidabile la lingua di questo documento breve. "
        "Conferma che la lingua di partenza è {language}."
    ),
    "btn_confirm_document_language": "Conferma la lingua: {language}",
    "btn_choose_correct_direction": "Scegli la direzione corretta",
    "error_document_translation_too_long": (
        "Il documento è troppo lungo da tradurre. Il massimo è {max_chars} caratteri."
    ),
    "error_document_translation_empty": "Il documento non contiene testo da tradurre.",
    "error_legacy_word_doc": (
        "Il vecchio formato Word .doc non è ancora supportato. "
        "Apri il documento in Word e salvalo in formato .docx."
    ),
    "admin_panel": "Pannello amministratore",
    "btn_admin_statistics": "Statistiche",
    "btn_admin_clients_csv": "Clienti CSV",
    "btn_admin_current_log": "Log corrente",
    "btn_admin_logs_zip": "Archivio log ZIP",
    "btn_admin_close": "Chiudi",
    "admin_disabled": "La sezione amministrativa è disattivata.",
    "admin_access_denied": "Accesso negato.",
    "admin_preparing_file": "Preparazione del file…",
    "admin_no_users": "Non ci sono ancora utenti.",
    "admin_export_complete": "Esportazione completata.",
    "admin_log_not_found": "Il log non è stato ancora creato.",
    "admin_logs_not_found": "Non sono disponibili log.",
    "admin_file_too_large": "Il file è troppo grande per essere inviato.",
    "admin_database_error": "Impossibile leggere il database.",
    "admin_csv_error": "Impossibile creare il file CSV.",
    "admin_zip_error": "Impossibile creare l’archivio ZIP.",
    "admin_log_error": "Impossibile leggere il log.",
    "admin_send_error": "Impossibile inviare il file.",
    "admin_retry_later": "Riprova più tardi.",
    "admin_closed": "Il pannello amministratore è chiuso.",
    "admin_statistics": (
        "Statistiche utenti\n\n"
        "Utenti totali: {total}\n"
        "Nuovi oggi: {today}\n"
        "Nuovi negli ultimi 7 giorni: {last_7}\n"
        "Nuovi negli ultimi 30 giorni: {last_30}\n"
        "Interfaccia russa: {ru}\n"
        "Interfaccia inglese: {en}\n"
        "Interfaccia italiana: {it}\n"
        "Primo utente: {first}\n"
        "Ultimo nuovo utente: {last}"
    ),
}
