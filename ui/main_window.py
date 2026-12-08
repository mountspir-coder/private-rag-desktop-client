"""
ui/main_window.py — Main window of the Private RAG Desktop Client.
Stage 5 (streaming, no flicker) + Stage 6 (sources, deletion, dynamic models):
• Chat is stored in `_chat_history`.
• Full re-render (with Markdown) happens only on:
    - welcome / theme switch / language switch / finalization / error.
• During streaming we append ONLY the delta to the current bot message
  via QTextCursor.insertText() — no clear(), no scroll jump, no flicker.
• Auto-scroll is applied on each delta flush if user was at the bottom.
• Blinking caret "▊" is shown while a stream is in progress.
• Language switcher (EN/RU) in the toolbar updates UI + chat + system prompt.
• Model list is loaded dynamically from Ollama; 🔄 button refreshes it.
• Sources panel: collapsible panel below chat shows retrieval hits.
  Clicking a source highlights the file in the left panel.
• File list: each row has a "×" delete button (setItemWidget approach).
  Multi-selection (Ctrl/Shift) + right-click context menu for batch delete.
  Existing files are loaded from ChromaDB on startup.
• Source-click highlight uses widget.setStyleSheet (variant B), because
  QListWidget QSS `item:selected` overrides item.setBackground(), and the
  custom widget from setItemWidget covers the item background anyway.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt, QSize, QTimer, QUrl
from PyQt6.QtGui import QColor, QTextCursor, QTextDocumentFragment
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTextBrowser,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from core.ollama_client import DEFAULT_LLM_MODEL, list_models
from core.rag_engine import TOP_K, clear_collection, delete_document, get_collection
from ui.i18n import I18n
from ui.styles import THEMES
from ui.workers import ChatWorker, IndexingWorker

logger = logging.getLogger(__name__)

THEME_DARK: str = "dark"
THEME_LIGHT: str = "light"
LEFT_PANEL_WIDTH: int = 260
WINDOW_DEFAULT_SIZE = (1100, 720)
STREAM_FLUSH_MS: int = 30
STREAMING_CARET: str = "▊"

MIN_MODEL_COMBO_WIDTH: int = 180
MAX_MODEL_COMBO_WIDTH: int = 440

# File list row geometry.
FILE_ITEM_WIDTH: int = 220
FILE_ITEM_HEIGHT: int = 32
DELETE_BTN_SIZE: int = 24

# Highlight flash color for source-click feedback.
_HIGHLIGHT_COLOR: str = "#ffff00"
_HIGHLIGHT_MS: int = 1000


class MainWindow(QMainWindow):
    """Application main window."""

    def __init__(self) -> None:
        super().__init__()
        self.i18n: I18n = I18n(lang="en")
        self._current_theme: str = THEME_DARK
        self._sources_visible: bool = True

        self._indexing_worker: IndexingWorker | None = None
        self._chat_worker: ChatWorker | None = None

        # Chat history: list of
        # {"role": "user"|"bot", "text": str, "streaming": bool, "sources": list}
        self._chat_history: list[dict[str, Any]] = []

        # Sources for the LAST bot message (shown in the collapsible panel).
        self._current_sources: list[dict[str, Any]] = []

        self._streaming_rendered_len: int = 0

        self._stream_timer = QTimer(self)
        self._stream_timer.setSingleShot(True)
        self._stream_timer.setInterval(STREAM_FLUSH_MS)
        self._stream_timer.timeout.connect(self._flush_streaming)

        self._build_ui()
        self._apply_theme(self._current_theme)
        self._load_models()
        self._populate_file_list_from_db()
        self._retranslate_ui()
        self._show_welcome_message()

    # ──────────────────────── UI construction ────────────────────────
    def _build_ui(self) -> None:
        self.setMinimumSize(*WINDOW_DEFAULT_SIZE)
        self._build_toolbar()
        self._build_central_area()
        self._build_status_bar()

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Main", self)
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        self.model_label = QLabel(self.i18n.tr("model_label"))
        toolbar.addWidget(self.model_label)

        self.model_combo = QComboBox(self)
        self.model_combo.setMinimumWidth(MIN_MODEL_COMBO_WIDTH)
        self.model_combo.setMaximumWidth(MAX_MODEL_COMBO_WIDTH)
        self.model_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents
        )
        self.model_combo.setToolTip(self.i18n.tr("model_combo_tooltip"))
        toolbar.addWidget(self.model_combo)

        self.refresh_models_button = QPushButton("🔄", self)
        self.refresh_models_button.setObjectName("refreshButton")
        self.refresh_models_button.setToolTip(
            self.i18n.tr("refresh_models_tooltip")
        )
        self.refresh_models_button.clicked.connect(self._on_refresh_models)
        toolbar.addWidget(self.refresh_models_button)

        toolbar.addSeparator()

        self._lang_en_button = QPushButton("EN", self)
        self._lang_en_button.setObjectName("langButton")
        self._lang_en_button.setCheckable(True)
        self._lang_en_button.setToolTip("Switch to English")
        self._lang_en_button.clicked.connect(lambda: self.set_language("en"))
        toolbar.addWidget(self._lang_en_button)

        self._lang_ru_button = QPushButton("RU", self)
        self._lang_ru_button.setObjectName("langButton")
        self._lang_ru_button.setCheckable(True)
        self._lang_ru_button.setToolTip("Переключить на русский")
        self._lang_ru_button.clicked.connect(lambda: self.set_language("ru"))
        toolbar.addWidget(self._lang_ru_button)

        toolbar.addSeparator()

        self.sources_button = QPushButton("📎", self)
        self.sources_button.setObjectName("sourcesButton")
        self.sources_button.setCheckable(True)
        self.sources_button.setChecked(self._sources_visible)
        self.sources_button.setToolTip(self.i18n.tr("sources_toggle_tooltip"))
        self.sources_button.clicked.connect(self._on_toggle_sources)
        toolbar.addWidget(self.sources_button)

        toolbar.addSeparator()

        self.theme_button = QPushButton("☀", self)
        self.theme_button.setObjectName("themeButton")
        self.theme_button.setToolTip(self.i18n.tr("theme_switch_to_light"))
        self.theme_button.clicked.connect(self._on_toggle_theme)
        toolbar.addWidget(self.theme_button)

    def _build_central_area(self) -> None:
        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.addWidget(self._build_left_panel())
        splitter.addWidget(self._build_right_panel())
        splitter.setSizes([LEFT_PANEL_WIDTH, WINDOW_DEFAULT_SIZE[0] - LEFT_PANEL_WIDTH])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        self.setCentralWidget(splitter)

    def _build_left_panel(self) -> QWidget:
        panel = QWidget(self)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        self.documents_label = QLabel(self.i18n.tr("documents"), panel)
        self.documents_label.setObjectName("sectionLabel")
        layout.addWidget(self.documents_label)

        self.file_list = QListWidget(panel)
        self.file_list.setSelectionMode(
            QListWidget.SelectionMode.ExtendedSelection
        )
        self.file_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.file_list.customContextMenuRequested.connect(
            self._on_file_list_context_menu
        )
        # Softer selection background so the trash button stays readable.
        # NOTE: this QSS rule overrides item.setBackground(), which is why
        # source-click highlight uses widget.setStyleSheet instead (variant B).
        self.file_list.setStyleSheet(
            "QListWidget::item { padding: 0px; }"
            "QListWidget::item:selected { background: #1e5a8a; }"
        )
        layout.addWidget(self.file_list, stretch=1)

        self.add_button = QPushButton(self.i18n.tr("add_document"), panel)
        self.add_button.setObjectName("addButton")
        self.add_button.clicked.connect(self._on_add_document)
        layout.addWidget(self.add_button)

        self.clear_button = QPushButton(self.i18n.tr("clear_database"), panel)
        self.clear_button.setObjectName("clearButton")
        self.clear_button.clicked.connect(self._on_clear_database)
        layout.addWidget(self.clear_button)

        return panel

    def _build_right_panel(self) -> QWidget:
        panel = QWidget(self)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        self.chat_browser = QTextBrowser(panel)
        # CRITICAL: setOpenLinks(False) disables internal navigation.
        # Without it, clicking a "source:..." anchor opens an external browser
        # or shows a blank page. The anchorClicked signal is still emitted,
        # so our handler works correctly.
        self.chat_browser.setOpenLinks(False)
        self.chat_browser.anchorClicked.connect(self._on_source_clicked)
        layout.addWidget(self.chat_browser, stretch=1)

        self.sources_panel = self._build_sources_panel()
        layout.addWidget(self.sources_panel)

        input_row = QHBoxLayout()
        input_row.setSpacing(8)

        self.input_field = QLineEdit(panel)
        self.input_field.setPlaceholderText(self.i18n.tr("input_placeholder"))
        self.input_field.returnPressed.connect(self._on_send)
        input_row.addWidget(self.input_field, stretch=1)

        self.send_button = QPushButton(self.i18n.tr("send"), panel)
        self.send_button.clicked.connect(self._on_send)
        input_row.addWidget(self.send_button)

        layout.addLayout(input_row)
        return panel

    def _build_sources_panel(self) -> QWidget:
        panel = QFrame(self)
        panel.setObjectName("sourcesPanel")
        panel.setFrameShape(QFrame.Shape.StyledPanel)
        panel.setFixedHeight(120)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        self.sources_header_label = QLabel(self.i18n.tr("sources_header"), panel)
        self.sources_header_label.setObjectName("sourcesHeader")
        layout.addWidget(self.sources_header_label)

        scroll = QScrollArea(panel)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self.sources_content = QWidget(scroll)
        self.sources_content_layout = QVBoxLayout(self.sources_content)
        self.sources_content_layout.setContentsMargins(0, 0, 0, 0)
        self.sources_content_layout.setSpacing(4)
        scroll.setWidget(self.sources_content)

        layout.addWidget(scroll, stretch=1)

        panel.setVisible(self._sources_visible)
        return panel

    def _build_status_bar(self) -> None:
        self.statusBar().showMessage(self.i18n.tr("status_ready"))

    # ──────────────────────── File list (setItemWidget approach) ────────────────────────
    def _populate_file_list_from_db(self) -> None:
        """Load existing files from ChromaDB and display them with delete buttons."""
        try:
            collection = get_collection()
            if collection.count() == 0:
                return

            result = collection.get(include=["metadatas"])
            filenames: set[str] = set()
            for meta in result.get("metadatas", []):
                if meta and "source" in meta:
                    filenames.add(meta["source"])

            for filename in sorted(filenames):
                self._add_file_to_list(filename)

            logger.info("Loaded %d file(s) from ChromaDB", len(filenames))
        except Exception as exc:
            logger.exception("Failed to load file list from database")

    def _add_file_to_list(self, filename: str) -> None:
        """Add a file row with a delete button to the left panel list."""
        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, filename)
        # CRITICAL: explicit sizeHint so QListWidget allocates enough space
        # for the custom widget. Without it, the widget may be clipped.
        item.setSizeHint(QSize(FILE_ITEM_WIDTH, FILE_ITEM_HEIGHT))
        item.setFlags(
            Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
        )

        self.file_list.addItem(item)
        self.file_list.setItemWidget(item, self._build_file_item_widget(filename))

    def _build_file_item_widget(self, filename: str) -> QWidget:
        """Build the row widget: [ filename label ............ × ]"""
        widget = QWidget(self.file_list)
        widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

        layout = QHBoxLayout(widget)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(6)

        name_label = QLabel(filename, widget)
        name_label.setObjectName("fileNameLabel")
        name_label.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        layout.addWidget(name_label, stretch=1)

        delete_btn = QPushButton("×", widget)
        delete_btn.setObjectName("deleteFileButton")
        delete_btn.setFixedSize(DELETE_BTN_SIZE, DELETE_BTN_SIZE)
        delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        delete_btn.setToolTip(self.i18n.tr("delete_file_tooltip"))
        # Capture filename in default arg to avoid late-binding bugs.
        delete_btn.clicked.connect(
            lambda checked, fn=filename: self._on_delete_file(fn)
        )
        layout.addWidget(delete_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._style_delete_button(delete_btn)
        return widget

    def _style_delete_button(self, btn: QPushButton) -> None:
        """Apply theme-aware styling to the delete button."""
        if self._current_theme == THEME_DARK:
            color = "#aaaaaa"
            hover = "#ff4444"
            bg = "rgba(255, 255, 255, 0.08)"
            bg_hover = "rgba(255, 68, 68, 0.25)"
            border = "#666666"
        else:
            color = "#555555"
            hover = "#cc0000"
            bg = "rgba(0, 0, 0, 0.05)"
            bg_hover = "rgba(204, 0, 0, 0.15)"
            border = "#cccccc"

        btn.setStyleSheet(
            f"QPushButton#deleteFileButton {{"
            f"  background: {bg}; border: 1px solid {border};"
            f"  color: {color}; font-size: 16px; font-weight: bold;"
            f"  border-radius: 3px; padding: 0px;"
            f"}}"
            f"QPushButton#deleteFileButton:hover {{ "
            f"  color: {hover}; background: {bg_hover};"
            f"  border-color: {hover};"
            f"}}"
        )

    def _retranslate_file_list(self) -> None:
        """Refresh trash-button tooltips when UI language changes."""
        tooltip = self.i18n.tr("delete_file_tooltip")
        for i in range(self.file_list.count()):
            widget = self.file_list.itemWidget(self.file_list.item(i))
            if widget:
                btn = widget.findChild(QPushButton, "deleteFileButton")
                if btn:
                    btn.setToolTip(tooltip)

    def _restyle_file_list(self) -> None:
        """Refresh trash-button colors when theme changes."""
        for i in range(self.file_list.count()):
            widget = self.file_list.itemWidget(self.file_list.item(i))
            if widget:
                btn = widget.findChild(QPushButton, "deleteFileButton")
                if btn:
                    self._style_delete_button(btn)

    def _remove_file_from_list(self, filename: str) -> None:
        """Remove a file row from the list by its stored filename."""
        for i in range(self.file_list.count()):
            item = self.file_list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == filename:
                self.file_list.takeItem(i)
                return

    # ──────────────────────── File deletion ────────────────────────
    def _on_delete_file(self, filename: str) -> None:
        """Handle click on a single file's delete button."""
        reply = QMessageBox.question(
            self,
            self.i18n.tr("confirm_delete_title"),
            self.i18n.tr("confirm_delete_single", filename=filename),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._perform_delete([filename])

    def _on_file_list_context_menu(self, position) -> None:
        """Show context menu when user right-clicks the file list."""
        selected = self.file_list.selectedItems()
        if not selected:
            return
        menu = QMenu(self)
        action = menu.addAction(self.i18n.tr("delete_selected"))
        action.triggered.connect(self._on_delete_selected)
        menu.exec(self.file_list.mapToGlobal(position))

    def _on_delete_selected(self) -> None:
        """Delete all currently selected files (multi-select via Ctrl/Shift)."""
        selected = self.file_list.selectedItems()
        if not selected:
            QMessageBox.information(
                self,
                self.i18n.tr("info"),
                self.i18n.tr("no_selection"),
            )
            return

        filenames = [
            it.data(Qt.ItemDataRole.UserRole) for it in selected
        ]

        if len(filenames) == 1:
            msg = self.i18n.tr("confirm_delete_single", filename=filenames[0])
        else:
            msg = self.i18n.tr(
                "confirm_delete_multiple",
                count=len(filenames),
                files="\n".join(f"  • {f}" for f in filenames),
            )

        reply = QMessageBox.question(
            self,
            self.i18n.tr("confirm_delete_title"),
            msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._perform_delete(filenames)

    def _perform_delete(self, filenames: list[str]) -> None:
        """Shared deletion logic for single and batch delete."""
        self._set_ui_busy(True)
        deleted_chunks = 0
        errors: list[str] = []

        for filename in filenames:
            try:
                n = delete_document(filename)
                deleted_chunks += n
                self._remove_file_from_list(filename)
                logger.info("Deleted '%s' (%d chunks)", filename, n)
            except Exception as exc:
                logger.exception("Failed to delete '%s'", filename)
                errors.append(f"{filename}: {exc}")

        if errors:
            self.statusBar().showMessage(
                self.i18n.tr("delete_partial", count=len(errors))
            )
            QMessageBox.warning(
                self,
                self.i18n.tr("error"),
                self.i18n.tr("delete_errors", errors="\n".join(errors)),
            )
        else:
            self.statusBar().showMessage(
                self.i18n.tr("delete_success", count=deleted_chunks)
            )

        self._set_ui_busy(False)

    # ──────────────────────── Model list ────────────────────────
    def _load_models(self) -> None:
        """Fetch the model list from Ollama and populate the combo box."""
        current = self.model_combo.currentText()
        self.model_combo.clear()

        models = list_models()
        if models:
            self.model_combo.addItems(models)
            if current and current in models:
                self.model_combo.setCurrentText(current)
            logger.info("Loaded %d model(s) from Ollama: %s", len(models), models)
        else:
            self.model_combo.addItem(DEFAULT_LLM_MODEL)
            logger.warning(
                "No models found in Ollama — falling back to '%s'",
                DEFAULT_LLM_MODEL,
            )

    def _on_refresh_models(self) -> None:
        """Handle the 🔄 button: reload models and show a status hint."""
        was_enabled = self.model_combo.isEnabled()
        self.model_combo.setEnabled(False)
        self.refresh_models_button.setEnabled(False)

        try:
            self._load_models()
            count = self.model_combo.count()
            self.statusBar().showMessage(
                self.i18n.tr("models_refreshed", count=count)
            )
        except Exception as exc:
            logger.exception("Failed to refresh model list")
            QMessageBox.warning(
                self,
                self.i18n.tr("error"),
                self.i18n.tr("refresh_models_failed", exc=exc),
            )
        finally:
            self.model_combo.setEnabled(was_enabled)
            self.refresh_models_button.setEnabled(True)

    # ──────────────────────── Sources panel ────────────────────────
    def _on_toggle_sources(self) -> None:
        """Toggle visibility of the sources panel."""
        self._sources_visible = not self._sources_visible
        self.sources_panel.setVisible(self._sources_visible)
        self.sources_button.setChecked(self._sources_visible)

    def _update_sources_panel(self, sources: list[dict[str, Any]]) -> None:
        """Render sources in the collapsible panel below the chat."""
        self._current_sources = sources

        while self.sources_content_layout.count():
            item = self.sources_content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not sources:
            no_sources_label = QLabel(
                self.i18n.tr("no_sources"), self.sources_content
            )
            no_sources_label.setObjectName("noSourcesLabel")
            self.sources_content_layout.addWidget(no_sources_label)
            self.sources_header_label.setText(self.i18n.tr("sources_header"))
            return

        count = len(sources)
        self.sources_header_label.setText(
            self.i18n.tr("sources_header_count", count=count)
        )

        for i, src in enumerate(sources, 1):
            source_widget = self._build_source_widget(i, src)
            self.sources_content_layout.addWidget(source_widget)

    def _build_source_widget(self, index: int, src: dict[str, Any]) -> QWidget:
        """Build a clickable source widget."""
        widget = QWidget(self.sources_content)
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(8)

        idx_label = QLabel(f"{index}.", widget)
        idx_label.setObjectName("sourceIndex")
        layout.addWidget(idx_label)

        filename = src.get("source", "unknown")
        chunk_idx = src.get("chunk_index", "?")
        distance = src.get("distance", 0)
        info_text = f"{filename} (chunk #{chunk_idx}, dist={distance:.3f})"
        info_label = QLabel(info_text, widget)
        info_label.setObjectName("sourceInfo")
        info_label.setToolTip(src.get("text", "")[:200])
        layout.addWidget(info_label, stretch=1)

        widget.setCursor(Qt.CursorShape.PointingHandCursor)
        widget.mousePressEvent = (
            lambda event, fn=filename: self._on_source_widget_clicked(fn)
        )
        return widget

    def _on_source_widget_clicked(self, filename: str) -> None:
        """Handle click on a source widget — highlight the file in the left panel."""
        self._highlight_file_in_list(filename)

    def _on_source_clicked(self, url: QUrl) -> None:
        """Handle click on a source anchor in the chat browser."""
        anchor = url.toString()
        if anchor.startswith("source:"):
            parts = anchor.split(":", 2)
            if len(parts) >= 2:
                filename = parts[1]
                self._highlight_file_in_list(filename)

    def _highlight_file_in_list(self, filename: str) -> None:
        """
        Highlight the given filename in the file list (left panel) with a flash.

        VARIANT B: we tint the custom row widget (from setItemWidget) via
        widget.setStyleSheet, NOT item.setBackground. Two reasons:
          1. QListWidget QSS rule `item:selected { background: ... }` has
             higher priority than item.setBackground() — the yellow flash
             was silently overridden by the blue selection background.
          2. The row is covered by the custom widget anyway, so painting
             the item background is invisible regardless of QSS.
        Painting the widget itself works in both themes and survives
        selection state changes.
        """
        for i in range(self.file_list.count()):
            item = self.file_list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == filename:
                self.file_list.setCurrentRow(i)
                self.file_list.setFocus()
                widget = self.file_list.itemWidget(item)
                if widget:
                    widget.setStyleSheet(
                        f"background-color: {_HIGHLIGHT_COLOR};"
                    )
                    QTimer.singleShot(
                        _HIGHLIGHT_MS,
                        lambda w=widget: w.setStyleSheet(""),
                    )
                break

    # ──────────────────────── Localization ────────────────────────
    def _retranslate_ui(self) -> None:
        self.setWindowTitle(self.i18n.tr("app_title"))
        self.documents_label.setText(self.i18n.tr("documents"))
        self.add_button.setText(self.i18n.tr("add_document"))
        self.clear_button.setText(self.i18n.tr("clear_database"))
        self.send_button.setText(self.i18n.tr("send"))
        self.input_field.setPlaceholderText(self.i18n.tr("input_placeholder"))
        self.model_label.setText(self.i18n.tr("model_label"))
        self.model_combo.setToolTip(self.i18n.tr("model_combo_tooltip"))
        self.refresh_models_button.setToolTip(
            self.i18n.tr("refresh_models_tooltip")
        )
        self.sources_button.setToolTip(self.i18n.tr("sources_toggle_tooltip"))
        self._update_theme_tooltip()
        self._update_language_buttons()
        self._retranslate_file_list()
        self.statusBar().showMessage(self.i18n.tr("status_ready"))

        if self._current_sources:
            self._update_sources_panel(self._current_sources)

    def set_language(self, lang: str) -> None:
        """Switch UI language and re-render all texts."""
        if lang not in ("en", "ru"):
            return
        self.i18n.set_language(lang)
        self._retranslate_ui()
        self._render_chat()

    def _update_language_buttons(self) -> None:
        current = self.i18n.language
        self._lang_en_button.setChecked(current == "en")
        self._lang_ru_button.setChecked(current == "ru")
        self._lang_en_button.setStyleSheet(
            "opacity: 1.0;" if current == "en" else "opacity: 0.5;"
        )
        self._lang_ru_button.setStyleSheet(
            "opacity: 1.0;" if current == "ru" else "opacity: 0.5;"
        )

    # ──────────────────────── Theme ────────────────────────
    def _apply_theme(self, theme_name: str) -> None:
        if theme_name not in THEMES:
            theme_name = THEME_DARK
        self._current_theme = theme_name
        self.setStyleSheet(THEMES[theme_name])
        self.theme_button.setText("☀" if theme_name == THEME_DARK else "☾")
        self._update_theme_tooltip()
        self._restyle_file_list()
        self._render_chat()

    def _update_theme_tooltip(self) -> None:
        key = (
            "theme_switch_to_light"
            if self._current_theme == THEME_DARK
            else "theme_switch_to_dark"
        )
        self.theme_button.setToolTip(self.i18n.tr(key))

    def _on_toggle_theme(self) -> None:
        new_theme = THEME_LIGHT if self._current_theme == THEME_DARK else THEME_DARK
        self._apply_theme(new_theme)

    # ──────────────────────── Chat history ────────────────────────
    def _show_welcome_message(self) -> None:
        self._chat_history = []
        self._chat_history.append({
            "role": "bot",
            "text": self.i18n.tr("chat_welcome"),
            "streaming": False,
            "sources": [],
        })
        self._render_chat()

    def _append_user_message(self, text: str) -> None:
        self._chat_history.append({
            "role": "user",
            "text": text,
            "streaming": False,
            "sources": [],
        })

    def _begin_bot_message(self) -> None:
        self._chat_history.append({
            "role": "bot",
            "text": "",
            "streaming": True,
            "sources": [],
        })
        self._streaming_rendered_len = 0

    def _finalize_last_bot_message(self) -> None:
        if self._chat_history and self._chat_history[-1]["role"] == "bot":
            text = self._chat_history[-1]["text"].rstrip()
            if text and text[-1] not in ".!?\n)]}…":
                text += "…"
                self._chat_history[-1]["text"] = text
            self._chat_history[-1]["streaming"] = False
        self._streaming_rendered_len = 0
        self._render_chat()

    # ──────────────────────── Full re-render ────────────────────────
    def _render_chat(self) -> None:
        was_at_bottom = self._is_at_bottom()
        self.chat_browser.clear()
        for msg in self._chat_history:
            self._insert_message(msg)

        if self._chat_history and self._chat_history[-1].get("streaming"):
            self._streaming_rendered_len = len(self._chat_history[-1]["text"])
        else:
            self._streaming_rendered_len = 0

        if was_at_bottom:
            QTimer.singleShot(0, self._scroll_to_bottom)

    def _insert_message(self, msg: dict[str, Any]) -> None:
        cursor = self.chat_browser.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        role = msg.get("role", "bot")
        text = msg.get("text", "")
        streaming = bool(msg.get("streaming", False))
        sources = msg.get("sources", [])

        if role == "bot":
            name_color = "#4ec9b0" if self._current_theme == THEME_DARK else "#0a7a5c"
            display_name = self.i18n.tr("bot")
        else:
            name_color = "#569cd6" if self._current_theme == THEME_DARK else "#0066cc"
            display_name = self.i18n.tr("you")

        cursor.insertHtml(
            f'<span style="color:{name_color}; font-weight:600;">{display_name}:</span>'
        )
        cursor.insertBlock()

        if text:
            try:
                fragment = QTextDocumentFragment.fromMarkdown(text)
                cursor.insertFragment(fragment)
            except Exception:
                logger.warning(
                    "Markdown render failed for role=%s — falling back to plain text",
                    role, exc_info=True,
                )
                cursor.insertText(text)

        if role == "bot" and sources:
            self._insert_inline_sources(cursor, sources)

        if streaming:
            self._insert_caret(cursor)

        cursor.insertBlock()

    def _insert_inline_sources(
        self, cursor: QTextCursor, sources: list[dict[str, Any]]
    ) -> None:
        header_color = "#808080" if self._current_theme == THEME_DARK else "#666666"
        cursor.insertHtml(
            f'<br><span style="color:{header_color}; font-size:11px; font-style:italic;">'
            f'{self.i18n.tr("sources_header")}:</span><br>'
        )

        for i, src in enumerate(sources, 1):
            filename = src.get("source", "unknown")
            chunk_idx = src.get("chunk_index", "?")
            distance = src.get("distance", 0)
            preview = src.get("text", "")[:80].replace("\n", " ").replace("<", "&lt;")

            anchor = f"source:{filename}:{chunk_idx}"
            line = (
                f'<span style="color:{header_color}; font-size:11px;">'
                f'  {i}. <a href="{anchor}" style="color:{header_color}; text-decoration:none;">'
                f'<b>{filename}</b></a> '
                f'(chunk #{chunk_idx}, dist={distance:.3f})<br>'
                f'  <i>{preview}...</i>'
                f'</span><br>'
            )
            cursor.insertHtml(line)

    def _insert_caret(self, cursor: QTextCursor) -> None:
        caret_color = "#4ec9b0" if self._current_theme == THEME_DARK else "#0a7a5c"
        cursor.insertHtml(
            f'<span style="color:{caret_color};">{STREAMING_CARET}</span>'
        )

    # ──────────────────────── Streaming ────────────────────────
    def _on_chat_chunk(self, chunk: str) -> None:
        if not self._chat_history or self._chat_history[-1]["role"] != "bot":
            return
        self._chat_history[-1]["text"] += chunk
        if not self._stream_timer.isActive():
            self._stream_timer.start()
        self.statusBar().showMessage(self.i18n.tr("status_receiving"))

    def _on_chat_sources(self, sources: list[dict[str, Any]]) -> None:
        if self._chat_history and self._chat_history[-1]["role"] == "bot":
            self._chat_history[-1]["sources"] = sources
            self._update_sources_panel(sources)

    def _flush_streaming(self) -> None:
        if not self._chat_history or not self._chat_history[-1].get("streaming"):
            return

        full_text: str = self._chat_history[-1]["text"]
        if len(full_text) <= self._streaming_rendered_len:
            return

        delta = full_text[self._streaming_rendered_len:]
        was_at_bottom = self._is_at_bottom()

        cursor = self.chat_browser.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        if self.chat_browser.toPlainText().endswith(STREAMING_CARET):
            cursor.deletePreviousChar()
        cursor.insertText(delta)
        self._insert_caret(cursor)

        self._streaming_rendered_len = len(full_text)
        if was_at_bottom:
            self._scroll_to_bottom()

    # ──────────────────────── Scroll helpers ────────────────────────
    def _is_at_bottom(self) -> bool:
        sb = self.chat_browser.verticalScrollBar()
        return sb.value() >= (sb.maximum() - 4)

    def _scroll_to_bottom(self) -> None:
        sb = self.chat_browser.verticalScrollBar()
        sb.setValue(sb.maximum())
        self.chat_browser.ensureCursorVisible()

    # ──────────────────────── UI busy state ────────────────────────
    def _set_ui_busy(self, busy: bool) -> None:
        self.add_button.setEnabled(not busy)
        self.clear_button.setEnabled(not busy)
        self.send_button.setEnabled(not busy)
        self.input_field.setEnabled(not busy)
        self.model_combo.setEnabled(not busy)
        self.refresh_models_button.setEnabled(not busy)
        self.sources_button.setEnabled(not busy)

    # ──────────────────────── Add Document ────────────────────────
    def _on_add_document(self) -> None:
        if self._indexing_worker is not None:
            return

        try:
            path, _ = QFileDialog.getOpenFileName(
                self,
                self.i18n.tr("file_dialog_caption"),
                "",
                self.i18n.tr("file_dialog_filter"),
            )
        except Exception as exc:
            logger.exception("File dialog failed")
            QMessageBox.warning(
                self,
                self.i18n.tr("error"),
                self.i18n.tr("file_dialog_failed", exc=exc),
            )
            return

        if not path:
            return

        filename = Path(path).name
        if self._file_is_listed(filename):
            QMessageBox.information(
                self,
                self.i18n.tr("info"),
                self.i18n.tr("file_already_listed", filename=filename),
            )
            return

        self._set_ui_busy(True)
        self.statusBar().showMessage(self.i18n.tr("status_parsing", filename=filename))

        worker = IndexingWorker(path, parent=self)
        worker.progress.connect(self._on_indexing_progress)
        worker.indexed.connect(self._on_indexing_indexed)
        worker.error.connect(self._on_indexing_error)
        worker.finished.connect(self._on_indexing_finished)
        self._indexing_worker = worker
        worker.start()

    def _file_is_listed(self, filename: str) -> bool:
        for i in range(self.file_list.count()):
            if self.file_list.item(i).data(Qt.ItemDataRole.UserRole) == filename:
                return True
        return False

    def _on_indexing_progress(self, message: str) -> None:
        self.statusBar().showMessage(message)

    def _on_indexing_indexed(self, filename: str, n_chunks: int) -> None:
        self._add_file_to_list(filename)
        self.statusBar().showMessage(
            self.i18n.tr("status_indexed", filename=filename, n_chunks=n_chunks)
        )

    def _on_indexing_error(self, message: str) -> None:
        self.statusBar().showMessage(self.i18n.tr("status_indexing_failed"))
        QMessageBox.critical(self, self.i18n.tr("indexing_error_title"), message)

    def _on_indexing_finished(self) -> None:
        self._set_ui_busy(False)
        self._indexing_worker = None

    # ──────────────────────── Clear Database ────────────────────────
    def _on_clear_database(self) -> None:
        if self.file_list.count() == 0:
            return

        reply = QMessageBox.question(
            self,
            self.i18n.tr("confirm_clear_title"),
            self.i18n.tr("confirm_clear_msg"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            clear_collection()
            self.file_list.clear()
            self.statusBar().showMessage(self.i18n.tr("status_database_cleared"))
            logger.info("ChromaDB collection cleared")
        except Exception as exc:
            logger.exception("Failed to clear collection")
            QMessageBox.critical(
                self,
                self.i18n.tr("error"),
                self.i18n.tr("failed_clear_db", exc=exc),
            )

    # ──────────────────────── Send (streaming chat) ────────────────────────
    def _on_send(self) -> None:
        if self._chat_worker is not None:
            return

        text = self.input_field.text().strip()
        if not text:
            return

        self._append_user_message(text)
        self._begin_bot_message()
        self._render_chat()
        self.input_field.clear()

        self._set_ui_busy(True)
        self.send_button.setText("...")
        self.statusBar().showMessage(self.i18n.tr("status_thinking"))

        worker = ChatWorker(
            question=text,
            model=self.model_combo.currentText(),
            top_k=TOP_K,
            lang=self.i18n.language,
            parent=self,
        )
        worker.chunk_received.connect(self._on_chat_chunk)
        worker.sources_ready.connect(self._on_chat_sources)
        worker.error.connect(self._on_chat_error)
        worker.finished.connect(self._on_chat_finished)
        self._chat_worker = worker
        worker.start()

    def _on_chat_error(self, message: str) -> None:
        if self._chat_history and self._chat_history[-1]["role"] == "bot":
            self._chat_history[-1]["text"] = f"[error] {message}"
            self._chat_history[-1]["streaming"] = False
        self._streaming_rendered_len = 0
        self._render_chat()
        self.statusBar().showMessage(self.i18n.tr("status_chat_failed"))
        QMessageBox.critical(self, self.i18n.tr("chat_error_title"), message)

    def _on_chat_finished(self) -> None:
        self._flush_streaming()
        self._finalize_last_bot_message()
        self._set_ui_busy(False)
        self.send_button.setText(self.i18n.tr("send"))
        self.statusBar().showMessage(self.i18n.tr("status_ready"))
        self._chat_worker = None