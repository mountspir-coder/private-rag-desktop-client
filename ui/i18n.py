"""
ui/i18n.py — Minimal localization layer.
Usage:
    from ui.i18n import I18n
    i18n = I18n(lang="en")
    i18n.tr("send")                              # -> "Send"
    i18n.tr("status_parsing", filename="a.pdf")  # -> "Parsing a.pdf..."
    i18n.tr("models_refreshed", count=3)         # -> "Loaded 3 model(s) from Ollama"
    i18n.tr("confirm_delete_single", filename="a.pdf")
"""
from __future__ import annotations

DEFAULT_LANGUAGE: str = "en"

_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        # Window / app
        "app_title":              "Private RAG Desktop Client",
        # Left panel
        "documents":              "Documents",
        "add_document":           "Add Document",
        "clear_database":         "Clear Database",
        "no_documents":           "(no documents yet)",
        # Right panel / chat
        "send":                   "Send",
        "input_placeholder":      "Ask a question about your documents...",
        "you":                    "You",
        "bot":                    "Bot",
        "chat_welcome":           "Welcome! Add a document on the left, then ask a question.",
        "stub_response":          "This is a stub response. RAG logic arrives in Stage 4.",
        # Toolbar
        "model_label":            "Model:",
        "model_combo_tooltip":    "Select the Ollama model for chat",
        "refresh_models_tooltip": "Refresh model list from Ollama",
        "sources_toggle_tooltip": "Show/hide sources panel",
        "theme_switch_to_light":  "Switch to light theme",
        "theme_switch_to_dark":   "Switch to dark theme",
        # Dialogs
        "file_dialog_caption":    "Add Document",
        "file_dialog_filter":     "Documents (*.pdf *.docx *.txt)",
        "confirm_clear_title":    "Confirm",
        "confirm_clear_msg":      "Clear all documents from the list?\n(The vector database will also be cleared.)",
        # Status bar
        "status_ready":           "Ready",
        "status_receiving":       "Receiving answer...",
        "status_parsing":         "Parsing {filename}...",
        "status_indexed":         "Indexed '{filename}' ({n_chunks} chunks)",
        "status_indexing_failed": "Indexing failed",
        "status_database_cleared":"Database cleared",
        "status_thinking":        "Thinking...",
        "status_chat_failed":     "Chat failed",
        "models_refreshed":       "Loaded {count} model(s) from Ollama",
        # Sources panel
        "sources_header":         "Sources",
        "sources_header_count":   "Sources ({count})",
        "no_sources":             "No sources available",
        # File deletion
        "delete_file_tooltip":    "Delete this file",
        "delete_selected":        "Delete selected",
        "no_selection":           "No files selected",
        "confirm_delete_title":   "Confirm deletion",
        "confirm_delete_single":  "Delete '{filename}' from the list?\n(The vector database chunks for this file will also be removed.)",
        "confirm_delete_multiple":"Delete {count} file(s) from the list?\n{files}\n(The vector database chunks for these files will also be removed.)",
        "delete_success":         "Deleted {count} chunk(s) from the database",
        "delete_partial":         "Deleted with errors ({count} failed)",
        "delete_errors":          "Some files could not be deleted:\n{errors}",
        # Message boxes
        "error":                  "Error",
        "info":                   "Info",
        "file_dialog_failed":     "File dialog failed: {exc}",
        "file_already_listed":    "'{filename}' is already in the list.\nRe-indexing will overwrite its chunks.",
        "indexing_error_title":   "Indexing error",
        "failed_clear_db":        "Failed to clear database: {exc}",
        "chat_error_title":       "Chat error",
        "refresh_models_failed":  "Failed to refresh model list: {exc}",
    },
    "ru": {
        # Window / app
        "app_title":              "Приватный RAG-клиент",
        # Left panel
        "documents":              "Документы",
        "add_document":           "Добавить документ",
        "clear_database":         "Очистить базу",
        "no_documents":           "(документов пока нет)",
        # Right panel / chat
        "send":                   "Отправить",
        "input_placeholder":      "Задайте вопрос по документам...",
        "you":                    "Вы",
        "bot":                    "Бот",
        "chat_welcome":           "Добро пожаловать! Добавьте документ слева и задайте вопрос.",
        "stub_response":          "Это заглушка. Логика RAG появится на Этапе 4.",
        # Toolbar
        "model_label":            "Модель:",
        "model_combo_tooltip":    "Выберите модель Ollama для чата",
        "refresh_models_tooltip": "Обновить список моделей из Ollama",
        "sources_toggle_tooltip": "Показать/скрыть панель источников",
        "theme_switch_to_light":  "Переключить на светлую тему",
        "theme_switch_to_dark":   "Переключить на тёмную тему",
        # Dialogs
        "file_dialog_caption":    "Добавить документ",
        "file_dialog_filter":     "Документы (*.pdf *.docx *.txt)",
        "confirm_clear_title":    "Подтверждение",
        "confirm_clear_msg":      "Очистить список документов?\n(Векторная база также будет очищена.)",
        # Status bar
        "status_ready":           "Готово",
        "status_receiving":       "Получение ответа...",
        "status_parsing":         "Разбор {filename}...",
        "status_indexed":         "Проиндексировано '{filename}' ({n_chunks} чанков)",
        "status_indexing_failed": "Ошибка индексации",
        "status_database_cleared":"База очищена",
        "status_thinking":        "Думаю...",
        "status_chat_failed":     "Ошибка чата",
        "models_refreshed":       "Загружено моделей из Ollama: {count}",
        # Sources panel
        "sources_header":         "Источники",
        "sources_header_count":   "Источники ({count})",
        "no_sources":             "Источники недоступны",
        # File deletion
        "delete_file_tooltip":    "Удалить этот файл",
        "delete_selected":        "Удалить выбранные",
        "no_selection":           "Файлы не выбраны",
        "confirm_delete_title":   "Подтверждение удаления",
        "confirm_delete_single":  "Удалить '{filename}' из списка?\n(Чанки этого файла также будут удалены из векторной базы.)",
        "confirm_delete_multiple":"Удалить {count} файл(ов) из списка?\n{files}\n(Чанки этих файлов также будут удалены из векторной базы.)",
        "delete_success":         "Удалено чанков из базы: {count}",
        "delete_partial":         "Удалено с ошибками ({count} не удалось)",
        "delete_errors":          "Не удалось удалить некоторые файлы:\n{errors}",
        # Message boxes
        "error":                  "Ошибка",
        "info":                   "Информация",
        "file_dialog_failed":     "Не удалось открыть диалог выбора файла: {exc}",
        "file_already_listed":    "'{filename}' уже в списке.\nПереиндексация перезапишет его чанки.",
        "indexing_error_title":   "Ошибка индексации",
        "failed_clear_db":        "Не удалось очистить базу: {exc}",
        "chat_error_title":       "Ошибка чата",
        "refresh_models_failed":  "Не удалось обновить список моделей: {exc}",
    },
}


class I18n:
    """Tiny dictionary-based localization helper."""

    def __init__(self, lang: str = DEFAULT_LANGUAGE) -> None:
        if lang not in _STRINGS:
            lang = DEFAULT_LANGUAGE
        self._lang: str = lang

    @property
    def language(self) -> str:
        return self._lang

    def set_language(self, lang: str) -> None:
        """Switch language. Falls back to default if the language is unknown."""
        if lang in _STRINGS:
            self._lang = lang

    def tr(self, key: str, **kwargs) -> str:
        """
        Translate a key. Unknown keys are returned as-is (visible in UI).

        Supports format placeholders via kwargs:
            i18n.tr("status_parsing", filename="a.pdf")
            i18n.tr("confirm_delete_single", filename="a.pdf")
        """
        text = _STRINGS.get(self._lang, {}).get(key, key)
        if kwargs:
            try:
                text = text.format(**kwargs)
            except (KeyError, IndexError):
                pass
        return text