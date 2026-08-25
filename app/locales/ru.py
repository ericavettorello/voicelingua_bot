"""Russian interface texts."""

TEXTS: dict[str, str] = {
    "choose_language": (
        "Choose your language\n"
        "Выберите язык\n"
        "Scegli la lingua"
    ),
    "welcome": (
        "Добро пожаловать в VoiceLingua Bot!\n"
        "\n"
        "Я помогу расшифровать аудио, перевести текст и выделить основные тезисы."
    ),
    "btn_transcribe": "🎙 Транскрибировать аудио",
    "btn_translate": "🌐 Перевести текст",
    "btn_key_points": "📋 Получить тезисы",
    "btn_change_language": "⚙️ Сменить язык",
    "btn_help": "❓ Помощь",
    "feature_coming_soon": "Эта функция будет добавлена на следующем этапе.",
    "help": (
        "VoiceLingua Bot работает с русским, английским и итальянским языками.\n"
        "\n"
        "Доступные функции:\n"
        "• транскрибация аудио;\n"
        "• перевод текста;\n"
        "• формирование кратких тезисов."
    ),
    "choose_audio_language": "Выберите язык аудиозаписи:",
    "send_audio_ru": "Отправьте голосовое сообщение или аудиофайл на русском языке.",
    "send_audio_en": "Send a voice message or an audio file in English.",
    "send_audio_it": "Invia un messaggio vocale o un file audio in italiano.",
    "btn_cancel": "↩️ Отмена",
    "btn_result_key_points": "📋 Получить тезисы",
    "btn_result_translate": "🌐 Перевести",
    "btn_result_new_audio": "🎙 Новое аудио",
    "processing_audio": "⏳ Обрабатываю аудио. Пожалуйста, подождите…",
    "transcription_header": "📝 Транскрибация:",
    "waiting_invalid_content": (
        "Пожалуйста, отправьте голосовое сообщение или аудиофайл."
    ),
    "error_unsupported_format": (
        "Этот формат не поддерживается. Отправьте голосовое сообщение или аудиофайл."
    ),
    "error_file_too_large": "Файл слишком большой. Максимальный размер — {max_mb} МБ.",
    "error_empty_or_corrupt": (
        "Файл пустой или повреждён. Отправьте другой аудиофайл."
    ),
    "error_ffmpeg_missing": (
        "Не удалось обработать голосовое сообщение. "
        "Отправьте аудиофайл в формате MP3, WAV или M4A."
    ),
    "error_conversion": "Не удалось обработать аудиофайл. Попробуйте другой файл.",
    "error_openai_unavailable": (
        "Сервис транскрибации временно недоступен. Попробуйте позже."
    ),
    "error_invalid_api_key": "Сервис временно недоступен. Попробуйте позже.",
    "error_timeout": (
        "Превышено время ожидания. Попробуйте отправить более короткий файл."
    ),
    "error_empty_transcription": (
        "Не удалось распознать речь в этом файле. Попробуйте другую запись."
    ),
    "error_unexpected": "Произошла ошибка. Попробуйте ещё раз или вернитесь в меню.",
    "error_service_unavailable": "Сервис временно недоступен. Попробуйте позже.",
    "choose_translation_direction": "Выберите направление перевода:",
    "send_text_for_translation": (
        "Отправьте текст для перевода.\n"
        "Чтобы отменить действие, отправьте /cancel."
    ),
    "processing_translation": "⏳ Перевожу текст. Пожалуйста, подождите…",
    "translation_header": "🌐 Перевод:",
    "btn_translate_another": "🌐 Перевести другой текст",
    "btn_result_main_menu": "🏠 Главное меню",
    "waiting_invalid_translation": (
        "Пожалуйста, отправьте текстовое сообщение для перевода."
    ),
    "error_empty_text": "Текст пустой. Отправьте текст для перевода.",
    "error_text_too_long": (
        "Текст слишком длинный. Максимальный размер — {max_chars} символов."
    ),
    "error_invalid_direction": (
        "Это направление перевода недоступно. Выберите другое направление."
    ),
    "error_model_unavailable": "Сервис перевода временно недоступен. Попробуйте позже.",
    "error_rate_limit": "Сервис сейчас перегружен. Попробуйте позже.",
    "error_timeout_translation": (
        "Превышено время ожидания. Попробуйте ещё раз или отправьте более короткий текст."
    ),
    "error_translation_unavailable": (
        "Сервис перевода временно недоступен. Попробуйте позже."
    ),
    "error_empty_translation": "Не удалось получить перевод. Попробуйте ещё раз.",
    "transcription_unavailable": (
        "Транскрибация больше недоступна. Отправьте аудио ещё раз."
    ),
    "choose_summary_language": "Выберите язык исходного текста:",
    "send_text_for_summary": (
        "Отправьте текст, из которого нужно выделить основные тезисы.\n"
        "Чтобы отменить действие, отправьте /cancel."
    ),
    "processing_summary": "⏳ Формирую тезисы. Пожалуйста, подождите…",
    "summary_header": "📋 Основные тезисы:",
    "btn_translate_summary": "🌐 Перевести тезисы",
    "btn_summary_another": "📋 Другой текст",
    "summary_word_question": "Хотите получить тезисы в документе Word?",
    "btn_summary_word_yes": "Да, получить Word",
    "btn_summary_word_no": "Нет",
    "summary_word_creating": "⏳ Формирую документ Word…",
    "summary_word_ready": "Документ Word с тезисами готов.",
    "summary_word_unavailable": "Тезисы больше недоступны. Сформируйте их повторно.",
    "error_summary_word_creation": (
        "Не удалось создать документ Word. Попробуйте ещё раз."
    ),
    "error_summary_word_send": "Не удалось отправить документ Word. Попробуйте ещё раз.",
    "btn_summary_word_retry": "Повторить",
    "waiting_invalid_summary": (
        "Пожалуйста, отправьте текстовое сообщение для формирования тезисов."
    ),
    "error_text_too_short": (
        "Текст слишком короткий для формирования содержательных тезисов."
    ),
    "error_unsupported_summary_language": "Этот язык не поддерживается.",
    "error_timeout_summary": (
        "Превышено время ожидания. Попробуйте ещё раз или отправьте более короткий текст."
    ),
    "error_summary_unavailable": "Сервис тезисов временно недоступен. Попробуйте позже.",
    "error_invalid_summary": "Не удалось сформировать тезисы. Попробуйте ещё раз.",
    "error_too_few_points": "Не удалось сформировать достаточно тезисов. Попробуйте другой текст.",
    "error_too_many_points": "Не удалось сформировать тезисы. Попробуйте ещё раз.",
    "stored_translation_unavailable": (
        "Перевод больше недоступен. Выполните перевод ещё раз."
    ),
    "summary_unavailable": "Тезисы больше недоступны. Отправьте текст ещё раз.",
    "choose_summary_source": "Выберите источник текста:",
    "btn_summary_type_text": "⌨️ Ввести текст",
    "btn_summary_send_document": "📄 Отправить документ",
    "btn_summary_another_document": "📄 Загрузить другой документ",
    "send_document_for_summary": (
        "Отправьте документ в формате PDF, DOCX или TXT.\n"
        "Чтобы отменить действие, отправьте /cancel."
    ),
    "processing_document": "⏳ Обрабатываю документ. Пожалуйста, подождите…",
    "waiting_invalid_document": (
        "Пожалуйста, отправьте документ в формате PDF, DOCX или TXT."
    ),
    "error_unsupported_document": (
        "Этот формат не поддерживается. Отправьте файл PDF, DOCX или TXT."
    ),
    "error_document_too_large": (
        "Файл слишком большой. Максимальный размер — {max_mb} МБ."
    ),
    "error_too_many_pages": (
        "В PDF слишком много страниц. Максимум — {max_pages} страниц."
    ),
    "error_pdf_encrypted": (
        "Этот PDF защищён паролем. Отправьте файл без защиты."
    ),
    "error_file_corrupt": "Файл повреждён. Отправьте другой документ.",
    "error_docx_unreadable": "Не удалось прочитать DOCX. Отправьте другой файл.",
    "error_txt_encoding": (
        "Не удалось прочитать текстовый файл. Сохраните его в кодировке UTF-8."
    ),
    "error_document_no_text": "В документе нет текста для формирования тезисов.",
    "error_pdf_scanned": (
        "Похоже, это отсканированный PDF. Распознавание текста пока не поддерживается."
    ),
    "error_document_language": (
        "Поддерживаются документы на русском, английском и итальянском языках."
    ),
    "error_document_too_long": (
        "Документ слишком длинный. Максимальный размер — {max_chars} символов."
    ),
    "error_too_many_chunks": (
        "Документ слишком длинный. Уменьшите объём текста и отправьте файл ещё раз."
    ),
    "error_document_download": "Не удалось загрузить файл. Попробуйте отправить его ещё раз.",
    "error_content_mismatch": (
        "Содержимое файла не соответствует формату. Отправьте корректный PDF, DOCX или TXT."
    ),
    "choose_translation_source": "Выберите источник перевода:",
    "btn_translation_type_text": "⌨️ Ввести текст",
    "btn_translation_send_document": "📄 Загрузить документ",
    "send_document_for_translation": (
        "Отправьте документ в формате PDF, DOCX или TXT.\n"
        "Большой документ может обрабатываться несколько минут.\n"
        "Чтобы отменить действие, отправьте /cancel."
    ),
    "document_translation_started": (
        "Документ принят. Начинаю перевод. Это может занять несколько минут."
    ),
    "document_translation_read": "Документ прочитан. Готовлю перевод…",
    "document_translation_progress": "Переведено {current} из {total} частей.",
    "document_translation_building": "Формируется итоговый файл…",
    "document_translation_done": "Перевод завершён.",
    "document_translation_preserving": (
        "Документ переводится с сохранением структуры."
    ),
    "document_translation_validating": "Структура документа проверяется…",
    "document_translation_partial_formatting": (
        "Сложное форматирование сохранено частично."
    ),
    "error_document_translation_corrupt": (
        "Документ повреждён. Отправьте другой файл."
    ),
    "error_document_translation_structure": (
        "Не удалось сохранить структуру документа. Попробуйте другой файл."
    ),
    "error_document_translation_unreadable": (
        "Итоговый Word невозможно открыть. Попробуйте другой документ."
    ),
    "btn_translate_document_other": "🌐 Перевести этот документ на другой язык",
    "btn_translation_another_document": "📄 Перевести другой документ",
    "waiting_invalid_document_translation": (
        "Пожалуйста, отправьте документ в формате PDF, DOCX или TXT."
    ),
    "error_document_language_mismatch": (
        "Язык документа не совпадает с выбранным исходным языком ({language}). "
        "Выберите правильное направление и отправьте файл снова."
    ),
    "error_document_translation_incomplete": (
        "Не удалось получить полный перевод документа. Попробуйте ещё раз."
    ),
    "error_document_translation_build": (
        "Не удалось сформировать итоговый файл. Попробуйте другой документ."
    ),
    "error_document_translation_send": (
        "Не удалось отправить файл. Попробуйте ещё раз."
    ),
    "error_document_translation_timeout": (
        "Перевод занял слишком много времени. Попробуйте документ меньшего объёма."
    ),
    "confirm_document_language": (
        "Не удалось надёжно определить язык короткого документа. "
        "Подтвердите, что исходный язык — {language}."
    ),
    "btn_confirm_document_language": "Подтвердить язык: {language}",
    "btn_choose_correct_direction": "Выбрать правильное направление",
    "error_document_translation_too_long": (
        "Документ слишком длинный для перевода. Максимум — {max_chars} символов."
    ),
    "error_document_translation_empty": "В документе нет текста для перевода.",
    "error_legacy_word_doc": (
        "Старый формат Word .doc пока не поддерживается. "
        "Откройте документ в Word и сохраните его в формате .docx."
    ),
    "admin_panel": "Панель администратора",
    "btn_admin_statistics": "Статистика",
    "btn_admin_clients_csv": "Клиенты CSV",
    "btn_admin_current_log": "Текущий журнал",
    "btn_admin_logs_zip": "Архив журналов ZIP",
    "btn_admin_close": "Закрыть",
    "admin_disabled": "Административный раздел отключён.",
    "admin_access_denied": "Доступ запрещён.",
    "admin_preparing_file": "Файл формируется…",
    "admin_no_users": "Пользователей пока нет.",
    "admin_export_complete": "Экспорт завершён.",
    "admin_log_not_found": "Журнал пока не создан.",
    "admin_logs_not_found": "Журналы отсутствуют.",
    "admin_file_too_large": "Файл слишком большой для отправки.",
    "admin_database_error": "Ошибка чтения базы данных.",
    "admin_csv_error": "Ошибка формирования CSV.",
    "admin_zip_error": "Ошибка формирования ZIP.",
    "admin_log_error": "Ошибка чтения журнала.",
    "admin_send_error": "Ошибка отправки файла.",
    "admin_retry_later": "Повторите позже.",
    "admin_closed": "Панель администратора закрыта.",
    "admin_statistics": (
        "Статистика пользователей\n\n"
        "Всего пользователей: {total}\n"
        "Новых сегодня: {today}\n"
        "Новых за 7 дней: {last_7}\n"
        "Новых за 30 дней: {last_30}\n"
        "Русский интерфейс: {ru}\n"
        "Английский интерфейс: {en}\n"
        "Итальянский интерфейс: {it}\n"
        "Первый пользователь: {first}\n"
        "Последний новый пользователь: {last}"
    ),
}
