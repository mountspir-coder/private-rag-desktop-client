# 📄 PROJECT_STATE — Private RAG Desktop Client

## 1. Метаданные и статус

| Поле | Значение |
| --- | --- |
| Название проекта | Private RAG Desktop Client (Local AI) |
| Стек | Python 3.10+, PyQt6, Ollama (llama3 + nomic-embed-text), ChromaDB, LangChain, PyInstaller |
| Текущая версия/этап | **v1.1.0** — MVP расширен: источники, управление документами, мультиязычность |
| Статус | 🟢 Готов к релизу / портфолио |
| Готово | Этапы 1–6 + Stage 7 (источники и управление) |
| В работе | — |
| Следующий | Пост-MVP улучшения (см. Бэклог) |
| Платформа | Windows 10/11 (x64) |

---

## 2. Архитектура (как это работает)

### Краткая схема (end-to-end):

При старте `startup_check.py` проверяет доступность Ollama (`ping()`) и наличие моделей (`has_model()`). Если всё в порядке — открывается GUI.

**Загрузка файлов из БД:**
`MainWindow.__init__()` → `_populate_file_list_from_db()` → `get_collection()` → чтение метаданных `source` → `_add_file_to_list()` для каждого уникального файла → отображение с кнопкой удаления ×.

**Индексация документа:**
Пользователь нажимает `Add Document` → `QFileDialog` → `IndexingWorker(QThread)` → `document_parser.extract_text()` → `rag_engine.index_document()` (чанкинг 1200/150 → эмбеддинги `nomic-embed-text` с префиксом `search_document:` → ChromaDB) → сигнал `indexed` → `_add_file_to_list()` (добавление в UI с кнопкой ×).

**Удаление документа:**
Клик на × → `_on_delete_file()` → `QMessageBox` подтверждение → `delete_document()` → `_remove_file_from_list()`.
Или: Ctrl/Shift + клик по нескольким файлам → правый клик → «Удалить выбранные» → `_perform_delete()` (batch delete).

**RAG-запрос со стримингом:**
Пользователь задаёт вопрос → `ChatWorker(QThread)` → `rag_engine.ask_stream_with_sources()` → top-10 чанков из ChromaDB (адаптивно: если чанков ≤15, берутся все) → промпт с локализованной системной инструкцией → `llama3` (Ollama) со `stream=True` → сигнал `sources_ready` (список источников) + сигнал `chunk_received` на каждый токен → `MainWindow._flush_streaming()` (инкрементальная вставка дельты через `QTextCursor`, без перерисовки всего чата) → плавный вывод без мерцания → по завершении `finished()` → `_finalize_last_bot_message()` → единичный full re-render с Markdown.

**Клик по источнику:**
Клик на ссылку в чате или на виджет в панели источников → `_highlight_file_in_list()` → `widget.setStyleSheet("background-color: #ffff00")` (вариант B, т.к. QSS `item:selected` перебивает `item.setBackground()`) → QTimer.singleShot(1000ms) → сброс стиля.

### Структура проекта:

```
rag_desktop_client/
 ├── chroma_db/                     # PersistentClient storage (next to .exe in build)
 ├── core/
 │   ├── __init__.py
 │   ├── ollama_client.py           # Ollama wrapper (host override, ping, has_model, list_models)
 │   └── rag_engine.py              # ChromaDB + chunking + retrieval + ask/ask_stream/ask_stream_with_sources/delete_document
 ├── parsers/
 │   ├── __init__.py
 │   ├── document_parser.py         # PDF/DOCX/TXT + typed exceptions
 │   └── _test_files/
 ├── ui/
 │   ├── __init__.py
 │   ├── i18n.py                    # en (default) + ru (полная локализация)
 │   ├── styles.py                  # DARK_THEME + LIGHT_THEME
 │   ├── workers.py                 # IndexingWorker + ChatWorker (QThread, сигнал sources_ready)
 │   └── main_window.py             # QMainWindow + streaming + QTextCursor rendering + sources panel + file deletion
 ├── main.py                        # Entry point + rotating logging + excepthook
 ├── startup_check.py               # Ollama & models validation on launch
 ├── rag_client.spec                # PyInstaller build configuration
 ├── requirements.txt               # Fixed production dependencies
 ├── README.md                      # English documentation for GitHub
 ├── sample_stage1.txt
 ├── app.log                        # rotating, max 1MB × 3
 └── PROJECT_STATE.md
```

---

## 3. Журнал фиксов и решений (Fix Log)

### Этапы 1–6 (сокращённо):
- **Fix 1–4:** Решение проблем с `OLLAMA_HOST=0.0.0.0`, API `ollama.Client`, форматом `/api/tags` и кодировкой `cp1251` в `.txt`.
- **Fix 5–6:** Мгновенная смена темы (QSS) и локализация без Qt Linguist (словари `_STRINGS`).
- **Fix 7–10:** Защита QThread от GC, разблокировка UI при исключениях, двухслойная защита форматов, traceback в логах (`logger.exception`).
- **Fix 11:** `QTextDocumentFragment.toHtml()` возвращает полный HTML-документ. Вложенность ломала парсер Qt, и сообщения не отображались. Решение: переход на `QTextCursor.insertFragment()` — прямая работа с документом без промежуточного HTML.
- **Fix 12:** Мерцание чата при стриминге из-за `clear()` на каждый токен. Решение: `_flush_streaming()` вставляет только дельту (новые символы) в конец, без перерисовки всего документа. Полный рендер (с Markdown) — только по завершении ответа.
- **Fix 13:** Ошибка `No module named PyInstaller` из-за несовместимости версии `6.3.0` с Python 3.13. Решение: установка актуальной версии через `pip install pyinstaller` (подобралась `6.22.1`).
- **Fix 14:** При сборке `.exe` папка `chroma_db` создавалась бы во временной папке `_MEIPASS`. Решение: в `core/rag_engine.py` добавлена проверка `sys.frozen` и `Path(sys.executable).resolve().parent`, чтобы база создавалась рядом с `.exe`.
- **Fix 15:** PyInstaller не видел скрытые зависимости `tiktoken` и `chromadb`. Решение: в `rag_client.spec` добавлены `tiktoken_ext`, `tiktoken_ext.openai_public` и `collect_submodules('chromadb')`.

### Этап 7 (новые фиксы):
- **Fix 16:** Захардкоженный список моделей `["llama3", "mistral", "phi3"]` не отражал реальные модели в Ollama. Решение: добавлена функция `list_models()` в `ollama_client.py`, динамическая загрузка в `_load_models()`, кнопка 🔄 для обновления без перезапуска.
- **Fix 17:** HuggingFace-модели (например, `hf.co/alexwkleung/Hy-MT2-7B-Abliterated-GGUF:Q4_K_M`) давали ошибку 404 при генерации, если срезать тег `:q4_K_M`. Решение: `list_models()` возвращает имена **как есть**, без очистки тегов.
- **Fix 18:** Кнопка корзины × не отображалась рядом с файлами. Причина: `setItemWidget` без явного `sizeHint` → виджет обрезался. Решение: `item.setSizeHint(QSize(220, 32))` + `item.setFlags(ItemIsSelectable | ItemIsEnabled)`.
- **Fix 19:** Emoji 🗑 не рендерится в Segoe UI на некоторых Windows-системах. Решение: заменён на символ `×` (U+00D7) с явной рамкой и фоном.
- **Fix 20:** При выделении строки в QListWidget синий фон выделения (`item:selected`) перекрывал кнопку ×. Решение: QSS `QListWidget::item:selected { background: #1e5a8a; }` для мягкого синего + кнопка с явным фоном `rgba(255, 255, 255, 0.08)`.
- **Fix 21:** Клик по источнику в чате показывал чёрный экран вместо подсветки файла. Причина: `setOpenExternalLinks(True)` пытался открыть `source:filename:chunk_idx` во внешнем браузере. Решение: `setOpenLinks(False)` + подключение `anchorClicked.connect(_on_source_clicked)`.
- **Fix 22:** Подсветка файла через `item.setBackground(QColor(255, 255, 0))` не работала — QSS `item:selected` имел более высокий приоритет. Решение: **вариант B** — `widget.setStyleSheet("background-color: #ffff00")` красит сам виджет строки, а не item под ним.
- **Fix 23:** Файлы, добавленные через UI, не имели `UserRole` → `_highlight_file_in_list` не находил их. Решение: `_add_file_to_list()` сохраняет `item.setData(Qt.ItemDataRole.UserRole, filename)`, `_on_indexing_indexed` вызывает `_add_file_to_list()` вместо `addItem()`.
- **Fix 24:** Модель "ленилась" и выдавала только 4 из 6 разделов ERP. Решение: в промпт добавлены инструкции "перечисли КАЖДЫЙ с нумерацией", "не объединяй", "не заменяй список общим описанием", "раскрой полностью".
- **Fix 25:** Модель путала "посчитай все пункты в контексте" с количеством чанков (3 чанка вместо 6 разделов). Решение: убрана инструкция "посчитай", добавлена "ищи все смысловые разделы по теме вопроса".
- **Fix 26:** Шум из нерелевантных документов (TZ-RAG) попадал в топ-20 чанков. Решение: `TOP_K=10` вместо 20 + адаптивный fallback (если чанков ≤15, берутся все).
- **Fix 27:** `QUrl.toString()` percent-кодирует пробелы и спецсимволы. Статус: не критично для текущих имён файлов (без пробелов в URL). Если появятся файлы с пробелами — нужно декодировать через `urllib.parse.unquote`.

---

## 4. Бэклог

### ✅ Сделано (v1.1.0)
- ☑ Ядро: RAG-движок, ChromaDB, Ollama API (embeddings, chat, stream).
- ☑ Парсинг: PDF (PyMuPDF), DOCX (python-docx), TXT (utf-8/cp1251).
- ☑ UI: PyQt6, QSplitter, Dark/Light темы, i18n (EN/RU).
- ☑ Многопоточность: QThread воркеры, плавный UI без зависаний.
- ☑ Стриминг: По токенам, с Markdown-рендерингом и автоскроллом.
- ☑ Надёжность: Startup check (Ollama + модели), Rotating logs.
- ☑ Сборка: PyInstaller `.exe` с корректными путями к базе.
- ☑ Динамический список моделей из Ollama (`list_models()`).
- ☑ Кнопка 🔄 для обновления списка моделей.
- ☑ Сворачиваемая панель источников (кнопка 📎).
- ☑ Кликабельные источники в чате и в панели.
- ☑ Подсветка файла при клике на источник (вариант B).
- ☑ Корзина × для удаления файлов (setItemWidget).
- ☑ Множественное выделение + контекстное меню для batch delete.
- ☑ Загрузка файлов из ChromaDB при старте.
- ☑ Функция `delete_document()` в `rag_engine.py`.
- ☑ Функция `ask_stream_with_sources()` в `rag_engine.py`.
- ☑ Сигнал `sources_ready` в `ChatWorker`.
- ☑ Локализованные промпты с анти-галлюцинациями (EN/RU).
- ☑ Префиксы `search_document:` / `search_query:` для эмбеддингов.
- ☑ Увеличен `CHUNK_SIZE` до 1200, `CHUNK_OVERLAP` до 150.
- ☑ Адаптивный `TOP_K=10` (если чанков ≤15, берутся все).
- ☑ Фикс чёрного экрана (`setOpenLinks(False)`).
- ☑ Полная локализация UI (EN/RU).
- ☑ Переключатель языка в toolbar.
- ☑ Эллипсис при обрыве ответа.

### 🔮 Пост-MVP (Идеи для развития)
- ☐ Поддержка Excel (`.xlsx`) через `openpyxl`.
- ☐ Порог релевантности в `search_chunks()` (`MAX_DISTANCE=0.32`) для отсечения шума.
- ☐ Декодирование URL через `urllib.parse.unquote` перед сравнением с `UserRole` (для файлов с пробелами/кириллицей).
- ☐ Отображение прогресса индексации (progress bar).
- ☐ Drag-and-drop файлов в левую панель.
- ☐ Поиск по документам (фильтрация списка файлов).
- ☐ Экспорт чата в Markdown/TXT.
- ☐ Настройка параметров чанкинга через UI (CHUNK_SIZE, CHUNK_OVERLAP).
- ☐ Настройка TOP_K через UI.
- ☐ CI/CD на GitHub Actions (сборка релизов при пуше тега).
- ☐ Поддержка изображений в PDF (OCR через Tesseract).
- ☐ Hybrid search (keyword + semantic).
- ☐ Reranking чанков через cross-encoder.
- ☐ Поддержка нескольких коллекций (разные базы знаний).
- ☐ Облачная синхронизация (опционально).
- ☐ Мобильная версия (Kivy/Flutter).

---

## 5. Тесты и валидация

### ✅ Выполнено
- **Test 1 — RAG core:** `python -m core.rag_engine` → корректный ответ с контекстом. ✅
- **Test 2 — Document parser:** `python -m parsers.document_parser` → `6/6 tests passed`. ✅
- **Test 3 — UI Smoke:** Открытие, темы, локализация, тулбар. ✅
- **Test 4 — Full Integration:** Индексация `.txt` / `.docx` / ошибки `.pdf` (скан). RAG-вопрос → стриминг → Markdown. Смена темы на лету во время чата. Автоскролл без мерцания. ✅
- **Test 5 — Startup Checks:** Отключенный Ollama → `QMessageBox` с инструкцией. Отсутствие модели → `QMessageBox` с `ollama pull`. ✅
- **Test 6 — Build & Executable:** `python -m PyInstaller rag_client.spec` → успешная сборка без ошибок. Запуск `dist\RAG_Desktop_Client.exe` → старт, проверка окружения, UI открывается. Создание папки `chroma_db` рядом с `.exe`. Добавление файла, индексация, вопрос, стриминг ответа — всё работает. ✅
- **Test 7 — Sources & Deletion (v1.1.0):** Клик по источнику → подсветка файла. Удаление файла через × → файл исчезает из списка и БД. Множественное выделение + batch delete. Загрузка файлов из БД при старте. ✅

### 📌 Известные ограничения (приняты в MVP v1.1.0)
- Сканированные PDF (без текстового слоя) не поддерживаются (явная ошибка, не silent fail).
- Markdown применяется только в конце стриминга (одна перерисовка) — компромисс ради отсутствия мерцания.
- `httpx` пишет INFO-логи в консоль/файл (можно заглушить `logging.getLogger("httpx").setLevel(logging.WARNING)`).
- `QUrl.toString()` percent-кодирует спецсимволы — не критично для текущих имён файлов, но может сломаться на файлах с пробелами/кириллицей в URL.

---

## 6. Ключевые параметры

| Параметр | Значение | Где |
| --- | --- | --- |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | `core/ollama_client.py` |
| `DEFAULT_LLM_MODEL` | `llama3` | `core/ollama_client.py` |
| `DEFAULT_EMBED_MODEL` | `nomic-embed-text` | `core/ollama_client.py` |
| `CHUNK_SIZE` | `1200` | `core/rag_engine.py` |
| `CHUNK_OVERLAP` | `150` | `core/rag_engine.py` |
| `TOP_K` | `10` | `core/rag_engine.py` |
| `STREAM_FLUSH_MS` | `30` | `ui/main_window.py` |
| `FILE_ITEM_WIDTH` | `220` | `ui/main_window.py` |
| `FILE_ITEM_HEIGHT` | `32` | `ui/main_window.py` |
| `DELETE_BTN_SIZE` | `24` | `ui/main_window.py` |
| `_HIGHLIGHT_COLOR` | `#ffff00` | `ui/main_window.py` |
| `_HIGHLIGHT_MS` | `1000` | `ui/main_window.py` |

---

## 7. Зависимости

```
chromadb>=0.4.0
langchain-text-splitters>=0.0.1
ollama>=0.1.0
PyMuPDF>=1.23.0
python-docx>=1.0.0
PyQt6>=6.6.0
PyInstaller>=6.0.0
```

---

**Дата последнего обновления:** 2026-12-08  
**Автор:** AI Assistant  
**Статус:** 🟢 Готов к релизу