from __future__ import annotations

import html
import re
import sys
from pathlib import Path

try:
    import markdown
    from PySide6.QtCore import QEvent, QTimer, Qt, QUrl
    from PySide6.QtGui import QAction, QCursor, QFont, QGuiApplication, QPixmap, QShowEvent
    from PySide6.QtWidgets import (
        QApplication,
        QFileDialog,
        QLabel,
        QMainWindow,
        QMessageBox,
        QPlainTextEdit,
        QSplitter,
        QTextBrowser,
        QTreeWidget,
        QTreeWidgetItem,
        QToolBar,
    )
except ImportError:
    print("This script requires PySide6 and markdown.")
    print("Install them with: pip install PySide6 markdown")
    raise SystemExit(1)


PREVIEW_CSS = """
body {
    font-family: "Segoe UI", Arial, sans-serif;
    color: #1f2937;
    background: #ffffff;
    max-width: 860px;
    margin: 0 auto;
    padding: 32px 40px 56px;
    line-height: 1.7;
    font-size: 16px;
}
h1, h2, h3, h4, h5, h6 {
    color: #0f172a;
    line-height: 1.2;
    margin-top: 1.6em;
    margin-bottom: 0.7em;
}
h1 { font-size: 2.25rem; border-bottom: 1px solid #e5e7eb; padding-bottom: 0.25em; }
h2 { font-size: 1.75rem; }
h3 { font-size: 1.35rem; }
p, ul, ol, blockquote, pre, table {
    margin-top: 0.9em;
    margin-bottom: 0.9em;
}
img {
    max-width: 100%;
    height: auto;
    border-radius: 10px;
    display: block;
    margin: 0 auto;
    box-shadow: 0 10px 30px rgba(15, 23, 42, 0.12);
}
.header-image {
    margin: 0 0 1.5em;
}
.header-image img {
    width: 100%;
    max-height: 420px;
    object-fit: cover;
}
.image-block {
    margin: 1.25em 0;
}
a {
    color: #0f62fe;
    text-decoration: none;
}
a:hover {
    text-decoration: underline;
}
blockquote {
    border-left: 4px solid #cbd5e1;
    margin-left: 0;
    padding: 0.1em 1em;
    color: #475569;
    background: #f8fafc;
}
pre, code {
    font-family: "Cascadia Code", "Consolas", monospace;
}
pre {
    background: #0f172a;
    color: #e2e8f0;
    padding: 16px;
    border-radius: 10px;
    overflow-x: auto;
}
code {
    background: #f1f5f9;
    padding: 0.15em 0.35em;
    border-radius: 6px;
}
pre code {
    background: transparent;
    padding: 0;
}
table {
    border-collapse: collapse;
    width: 100%;
}
th, td {
    border: 1px solid #d1d5db;
    padding: 10px 12px;
    text-align: left;
}
th {
    background: #f8fafc;
}
hr {
    border: none;
    border-top: 1px solid #e5e7eb;
    margin: 2em 0;
}
"""


class QmdBlogEditor(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.current_folder: Path | None = None
        self.current_file: Path | None = None
        self._screen_geometry_initialized = False
        self.hovered_image_path: Path | None = None

        self.setWindowTitle("QMD Blog Editor")

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Open a folder that contains index.qmd to start editing.")
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.editor.setFont(QFont("Cascadia Code", 11))

        self.preview = QTextBrowser()
        self.preview.setOpenExternalLinks(True)
        self.preview.setReadOnly(True)

        self.file_explorer = QTreeWidget()
        self.file_explorer.setHeaderLabel("Folder Contents")
        self.file_explorer.setMinimumWidth(220)
        self.file_explorer.setAlternatingRowColors(True)
        self.file_explorer.itemDoubleClicked.connect(self.handle_file_item_activation)
        self.file_explorer.setMouseTracking(True)
        self.file_explorer.viewport().setMouseTracking(True)
        self.file_explorer.viewport().installEventFilter(self)

        self.image_preview_popup = QLabel(None, Qt.WindowType.ToolTip)
        self.image_preview_popup.setStyleSheet(
            "QLabel { background: white; border: 1px solid #cbd5e1; padding: 6px; }"
        )
        self.image_preview_popup.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_preview_popup.hide()

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.file_explorer)
        splitter.addWidget(self.editor)
        splitter.addWidget(self.preview)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 1)
        splitter.setSizes([260, 620, 620])

        self.setCentralWidget(splitter)

        self.preview_timer = QTimer(self)
        self.preview_timer.setInterval(250)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.update_preview)

        self.editor.textChanged.connect(self.handle_text_changed)

        self._build_toolbar()
        self.statusBar().showMessage("Choose a folder to open index.qmd.")
        self.update_preview()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._screen_geometry_initialized:
            return

        self._screen_geometry_initialized = True
        self.fit_to_current_screen()

    def fit_to_current_screen(self) -> None:
        screen = QGuiApplication.screenAt(QCursor.pos())
        if screen is None:
            screen = self.screen() or QGuiApplication.primaryScreen()

        if screen is None:
            return

        available_geometry = screen.availableGeometry()
        safe_margin = 24
        bounded_geometry = available_geometry.adjusted(
            safe_margin,
            safe_margin,
            -safe_margin,
            -safe_margin,
        )

        width = max(1000, int(bounded_geometry.width() * 0.88))
        height = max(700, int(bounded_geometry.height() * 0.85))
        width = min(width, bounded_geometry.width())
        height = min(height, bounded_geometry.height())

        x = bounded_geometry.x() + (bounded_geometry.width() - width) // 2
        y = bounded_geometry.y() + (bounded_geometry.height() - height) // 2
        self.resize(width, height)
        self.move(x, y)

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Main Toolbar")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        open_action = QAction("Open Folder", self)
        open_action.triggered.connect(self.choose_folder)
        toolbar.addAction(open_action)

        save_action = QAction("Save", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self.save_file)
        toolbar.addAction(save_action)

        refresh_action = QAction("Refresh Preview", self)
        refresh_action.setShortcut("F5")
        refresh_action.triggered.connect(self.update_preview)
        toolbar.addAction(refresh_action)

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Blog Post Folder")
        if not folder:
            return

        selected_folder = Path(folder)
        qmd_file = selected_folder / "index.qmd"
        if not qmd_file.exists():
            QMessageBox.warning(
                self,
                "Missing index.qmd",
                f'The selected folder does not contain "index.qmd":\n{qmd_file}',
            )
            return

        self.load_file(qmd_file)

    def load_file(self, file_path: Path) -> None:
        try:
            content = file_path.read_text(encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "Open Failed", f"Could not open file:\n{exc}")
            return

        self.current_folder = file_path.parent
        self.current_file = file_path
        self.populate_file_explorer()

        self.editor.blockSignals(True)
        self.editor.setPlainText(content)
        self.editor.blockSignals(False)

        self.editor.document().setModified(False)
        self.setWindowTitle(f"QMD Blog Editor - {file_path}")
        self.statusBar().showMessage(f"Editing {file_path}")
        self.update_preview()

    def save_file(self) -> None:
        if not self.current_file:
            QMessageBox.information(self, "No File Open", "Open a folder before saving.")
            return

        try:
            self.current_file.write_text(self.editor.toPlainText(), encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "Save Failed", f"Could not save file:\n{exc}")
            return

        self.editor.document().setModified(False)
        self.statusBar().showMessage(f"Saved {self.current_file}", 3000)

    def handle_text_changed(self) -> None:
        self.preview_timer.start()

    def update_preview(self) -> None:
        qmd_text = self.editor.toPlainText()
        front_matter = self.extract_front_matter(qmd_text)
        preview_title = self.extract_qmd_title(front_matter)
        header_image = self.extract_qmd_header_image(front_matter)
        self.update_window_title(preview_title)
        markdown_text = self.strip_qmd_front_matter(qmd_text)
        preview_scroll_ratio = self.editor_anchor_ratio(qmd_text, markdown_text)
        html_body = markdown.markdown(
            markdown_text,
            extensions=[
                "extra",
                "admonition",
                "sane_lists",
                "toc",
            ],
            output_format="html5",
        )
        html_body = self.normalize_image_blocks(html_body)

        if header_image:
            image_src = html.escape(header_image, quote=True)
            header_image_html = (
                f'<div class="header-image"><img src="{image_src}" alt="Header image"></div>'
            )
            html_body = f"{header_image_html}\n{html_body}" if html_body else header_image_html

        if preview_title:
            title_html = f"<h1>{html.escape(preview_title)}</h1>"
            html_body = f"{title_html}\n{html_body}" if html_body else title_html

        page_html = f"""
        <html>
            <head>
                <meta charset="utf-8">
                <style>{PREVIEW_CSS}</style>
            </head>
            <body>{html_body}</body>
        </html>
        """

        if self.current_folder:
            self.preview.document().setBaseUrl(
                QUrl.fromLocalFile(str(self.current_folder.resolve()) + "/")
            )

        self.preview.setHtml(page_html)
        QTimer.singleShot(0, lambda: self.scroll_preview_to_ratio(preview_scroll_ratio))

    def populate_file_explorer(self) -> None:
        self.file_explorer.clear()
        self.hide_image_preview()

        if not self.current_folder:
            return

        root_item = QTreeWidgetItem([self.current_folder.name])
        root_item.setData(0, Qt.ItemDataRole.UserRole, str(self.current_folder))
        self.file_explorer.addTopLevelItem(root_item)
        self.add_folder_items(root_item, self.current_folder)
        root_item.setExpanded(True)

    def add_folder_items(self, parent_item: QTreeWidgetItem, folder: Path) -> None:
        entries = sorted(
            folder.iterdir(),
            key=lambda path: (path.is_file(), path.name.lower()),
        )
        for entry in entries:
            child_item = QTreeWidgetItem([entry.name])
            child_item.setData(0, Qt.ItemDataRole.UserRole, str(entry))
            parent_item.addChild(child_item)
            if entry.is_dir():
                self.add_folder_items(child_item, entry)

    def handle_file_item_activation(self, item: QTreeWidgetItem, column: int) -> None:
        del column
        file_path = self.item_path(item)
        if file_path is None or file_path.is_dir():
            item.setExpanded(not item.isExpanded())
            return

        if file_path.suffix.lower() == ".qmd":
            self.load_file(file_path)

    def eventFilter(self, watched: object, event: QEvent) -> bool:
        if watched is self.file_explorer.viewport():
            if event.type() == QEvent.Type.MouseMove:
                item = self.file_explorer.itemAt(event.pos())
                self.update_hover_preview(item)
            elif event.type() in (QEvent.Type.Leave, QEvent.Type.HoverLeave):
                self.hide_image_preview()

        return super().eventFilter(watched, event)

    def update_hover_preview(self, item: QTreeWidgetItem | None) -> None:
        file_path = self.item_path(item)
        if file_path is None or file_path.suffix.lower() != ".png" or not file_path.is_file():
            self.hide_image_preview()
            return

        if self.hovered_image_path == file_path and self.image_preview_popup.isVisible():
            self.position_image_preview()
            return

        pixmap = QPixmap(str(file_path))
        if pixmap.isNull():
            self.hide_image_preview()
            return

        preview_pixmap = pixmap.scaled(
            520,
            380,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.image_preview_popup.setPixmap(preview_pixmap)
        self.image_preview_popup.adjustSize()
        self.hovered_image_path = file_path
        self.position_image_preview()
        self.image_preview_popup.show()

    def position_image_preview(self) -> None:
        cursor_position = QCursor.pos()
        target_x = cursor_position.x() + 20
        target_y = cursor_position.y() + 20

        screen = QGuiApplication.screenAt(cursor_position) or QGuiApplication.primaryScreen()
        if screen is not None:
            geometry = screen.availableGeometry()
            target_x = min(target_x, geometry.right() - self.image_preview_popup.width())
            target_y = min(target_y, geometry.bottom() - self.image_preview_popup.height())
            target_x = max(geometry.left(), target_x)
            target_y = max(geometry.top(), target_y)

        self.image_preview_popup.move(target_x, target_y)

    def hide_image_preview(self) -> None:
        self.hovered_image_path = None
        self.image_preview_popup.hide()

    @classmethod
    def strip_qmd_front_matter(cls, text: str) -> str:
        front_matter_match = cls.front_matter_match(text)
        if not front_matter_match:
            return text

        return text[front_matter_match.end():]

    def update_window_title(self, preview_title: str | None) -> None:
        if self.current_file and preview_title:
            self.setWindowTitle(f"QMD Blog Editor - {preview_title}")
            return

        if self.current_file:
            self.setWindowTitle(f"QMD Blog Editor - {self.current_file}")
            return

        self.setWindowTitle("QMD Blog Editor")

    @staticmethod
    def extract_qmd_title(front_matter: str | None) -> str | None:
        if not front_matter:
            return None

        title_match = re.search(r'(?mi)^\s*title:\s*["\']?(.*?)["\']?\s*$', front_matter)
        if not title_match:
            return None

        title = title_match.group(1).strip()
        return title or None

    @staticmethod
    def extract_qmd_header_image(front_matter: str | None) -> str | None:
        if not front_matter:
            return None

        image_keys = ("image", "banner", "header-image", "image-header", "hero-image")
        for key in image_keys:
            image_match = re.search(
                rf'(?mi)^\s*{re.escape(key)}:\s*["\']?(.*?)["\']?\s*$',
                front_matter,
            )
            if image_match:
                image_path = image_match.group(1).strip()
                if image_path:
                    return image_path

        return None

    @staticmethod
    def normalize_image_blocks(html_body: str) -> str:
        image_block_pattern = r"<p>\s*(<img\b[^>]*?/?>)\s*</p>"
        return re.sub(image_block_pattern, r'<div class="image-block">\1</div>', html_body, flags=re.IGNORECASE)

    def editor_anchor_ratio(self, qmd_text: str, markdown_text: str) -> float:
        cursor = self.editor.textCursor()
        front_matter_lines = self.front_matter_line_count(qmd_text)
        content_block_index = max(0, cursor.blockNumber() - front_matter_lines)
        total_blocks = max(1, markdown_text.count("\n") + 1)

        if total_blocks <= 1:
            return 0.0

        base_ratio = content_block_index / max(1, total_blocks - 1)
        cursor_rect = self.editor.cursorRect(cursor)
        viewport_height = max(1, self.editor.viewport().height())
        viewport_ratio = cursor_rect.center().y() / viewport_height
        adjusted_ratio = base_ratio - ((viewport_ratio - 0.35) * 0.08)
        return min(1.0, max(0.0, adjusted_ratio))

    def scroll_preview_to_ratio(self, ratio: float) -> None:
        scrollbar = self.preview.verticalScrollBar()
        if scrollbar is None:
            return

        scroll_range = scrollbar.maximum() - scrollbar.minimum()
        target_value = scrollbar.minimum() + int(scroll_range * ratio) - int(scrollbar.pageStep() * 0.18)
        target_value = max(scrollbar.minimum(), min(scrollbar.maximum(), target_value))
        scrollbar.setValue(target_value)

    @staticmethod
    def front_matter_line_count(text: str) -> int:
        front_matter_match = QmdBlogEditor.front_matter_match(text)
        if not front_matter_match:
            return 0

        return front_matter_match.group(0).count("\n")

    @staticmethod
    def extract_front_matter(text: str) -> str | None:
        front_matter_match = QmdBlogEditor.front_matter_match(text)
        if not front_matter_match:
            return None

        return front_matter_match.group(1)

    @staticmethod
    def front_matter_match(text: str) -> re.Match[str] | None:
        return re.match(r"^\s*---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", text, re.DOTALL)

    @staticmethod
    def item_path(item: QTreeWidgetItem | None) -> Path | None:
        if item is None:
            return None

        raw_path = item.data(0, Qt.ItemDataRole.UserRole)
        if not raw_path:
            return None

        return Path(raw_path)


def main() -> int:
    app = QApplication(sys.argv)
    window = QmdBlogEditor()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
